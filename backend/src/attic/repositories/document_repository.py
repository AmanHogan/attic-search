"""SQL for `documents` and the tables hanging off them: `amounts`, `tags`, `people`, `pages`."""

import sqlite3
from typing import Literal

from attic.core import config

SortKey = Literal["date", "title", "amount"]
"""How the document list can be ordered."""

DocumentField = str | int | None
"""A value written to a `documents` column."""

_ORDER: dict[SortKey, str] = {
    "date": "d.doc_date_start IS NULL, d.doc_date_start DESC",
    "title": "d.title COLLATE NOCASE",
    "amount": "a.amount_cents IS NULL, a.amount_cents DESC",
}
"""ORDER BY clause for each sort key."""

_COLUMNS = {"date_start": "doc_date_start", "date_end": "doc_date_end"}
"""API field names that differ from their `documents` column."""


def exists(conn: sqlite3.Connection, doc_id: str) -> bool:
    """Whether a document exists.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_id (str): Document to check.

    Returns:
        bool: True if it exists.
    """
    return conn.execute("SELECT 1 FROM documents WHERE doc_id = ?", (doc_id,)).fetchone() is not None


def list_documents(
    conn: sqlite3.Connection,
    doc_type: str | None,
    year: int | None,
    has_amount: bool | None,
    sort: SortKey,
    limit: int,
    offset: int,
) -> tuple[int, list[sqlite3.Row]]:
    """One page of documents matching the filters, with their money, page count, and tags.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_type (str | None): Only this type.
        year (int | None): Only documents whose date range touches this year.
        has_amount (bool | None): True for only documents with money, False for only those without.
        sort (SortKey): Ordering.
        limit (int): Most rows.
        offset (int): Rows to skip.

    Returns:
        tuple[int, list[sqlite3.Row]]: Total matching documents, and this page's rows.
    """
    where, params = ["1 = 1"], list[str | int]()
    if doc_type:
        where.append("d.doc_type = ?")
        params.append(doc_type)
    if year:
        where.append("d.doc_date_start <= ? AND d.doc_date_end >= ?")
        params += [f"{year}-12-31", f"{year}-01-01"]
    if has_amount is not None:
        where.append("a.doc_id IS NOT NULL" if has_amount else "a.doc_id IS NULL")
    clause = " AND ".join(where)

    total = int(
        conn.execute(
            f"SELECT count(*) FROM documents d LEFT JOIN amounts a USING (doc_id) WHERE {clause}", params
        ).fetchone()[0]
    )
    rows = conn.execute(
        "SELECT d.doc_id, d.title, d.doc_type, d.doc_date_start AS date_start,"
        " d.doc_date_end AS date_end, d.summary, d.caption, d.sensitive,"
        " a.kind, a.party, a.amount_cents / 100.0 AS amount, a.category, a.service, a.odometer,"
        " (SELECT count(*) FROM pages p WHERE p.doc_id = d.doc_id) AS page_count,"
        " (SELECT p.page_id FROM pages p WHERE p.doc_id = d.doc_id"
        "   AND p.image_path IS NOT NULL ORDER BY p.page_no LIMIT 1) AS first_page_id,"
        " (SELECT group_concat(t.tag, ', ') FROM tags t WHERE t.doc_id = d.doc_id) AS tags"
        " FROM documents d LEFT JOIN amounts a USING (doc_id)"
        f" WHERE {clause} ORDER BY {_ORDER[sort]} LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()
    return total, rows


def get_document(conn: sqlite3.Connection, doc_id: str) -> sqlite3.Row | None:
    """A document's own facts.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_id (str): Document to read.

    Returns:
        sqlite3.Row | None: Its row, or None if there is no such document.
    """
    row: sqlite3.Row | None = conn.execute(
        "SELECT doc_id, title, doc_type, doc_date_start AS date_start, doc_date_end AS date_end,"
        " summary, caption, sensitive, created_at FROM documents WHERE doc_id = ?",
        (doc_id,),
    ).fetchone()
    return row


def list_pages(conn: sqlite3.Connection, doc_id: str) -> list[sqlite3.Row]:
    """A document's pages in order, with where their active text is stored.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_id (str): Document to read.

    Returns:
        list[sqlite3.Row]: Rows with page_id, page_no, source_filename, text_path, engine,
            confidence, has_image.
    """
    return conn.execute(
        "SELECT p.page_id, p.page_no, r.source_filename, t.text_path, t.engine, t.confidence,"
        " p.image_path IS NOT NULL AS has_image"
        " FROM pages p JOIN raw_files r ON r.sha256 = p.raw_sha256"
        " LEFT JOIN page_text t ON t.page_id = p.page_id AND t.is_active = 1"
        " WHERE p.doc_id = ? ORDER BY p.page_no",
        (doc_id,),
    ).fetchall()


def get_amount(conn: sqlite3.Connection, doc_id: str) -> sqlite3.Row | None:
    """A document's money, in dollars.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_id (str): Document to read.

    Returns:
        sqlite3.Row | None: Its `amounts` row, or None if it has no money.
    """
    row: sqlite3.Row | None = conn.execute(
        "SELECT kind, party, date, amount_cents / 100.0 AS amount, odometer, service, category"
        " FROM amounts WHERE doc_id = ?",
        (doc_id,),
    ).fetchone()
    return row


def list_tags(conn: sqlite3.Connection, doc_id: str) -> list[str]:
    """A document's tags, sorted."""
    return [r[0] for r in conn.execute("SELECT tag FROM tags WHERE doc_id = ? ORDER BY tag", (doc_id,))]


def list_people(conn: sqlite3.Connection, doc_id: str) -> list[str]:
    """The people a document names."""
    return [r[0] for r in conn.execute("SELECT name FROM people WHERE doc_id = ?", (doc_id,))]


def update_document(
    conn: sqlite3.Connection,
    doc_id: str,
    fields: dict[str, DocumentField],
    tags: list[str] | None,
    people: list[str] | None,
) -> None:
    """Change a document's facts and queue it to be indexed again, in one transaction.

    The chunk header carries type, date, and title, so any correction means re-indexing.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_id (str): Document to change.
        fields (dict[str, DocumentField]): Column values by API field name.
        tags (list[str] | None): Replaces all tags; None leaves them.
        people (list[str] | None): Replaces all people; None leaves them.
    """
    with conn:
        if fields:
            assignments = ", ".join(f"{_COLUMNS.get(k, k)} = ?" for k in fields)
            conn.execute(f"UPDATE documents SET {assignments} WHERE doc_id = ?", [*fields.values(), doc_id])
        if tags is not None:
            conn.execute("DELETE FROM tags WHERE doc_id = ?", (doc_id,))
            conn.executemany(
                "INSERT OR IGNORE INTO tags (doc_id, tag) VALUES (?, ?)", [(doc_id, t) for t in tags]
            )
        if people is not None:
            conn.execute("DELETE FROM people WHERE doc_id = ?", (doc_id,))
            conn.executemany(
                "INSERT OR IGNORE INTO people (doc_id, name) VALUES (?, ?)", [(doc_id, p) for p in people]
            )
        conn.execute(
            "UPDATE jobs SET status = 'pending' WHERE target_id = ? AND stage = ?",
            (doc_id, config.INDEX_STAGE),
        )


def upsert_amount(
    conn: sqlite3.Connection,
    doc_id: str,
    kind: str,
    party: str | None,
    date: str | None,
    cents: int | None,
    odometer: int | None,
    service: str | None,
    category: str | None,
) -> None:
    """Set a document's money, replacing whatever was there.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_id (str): Document to change.
        kind (str): "receipt", "estimate", or "award".
        party (str | None): Who was paid, or who paid.
        date (str | None): Date of the payment.
        cents (int | None): Grand total in cents.
        odometer (int | None): Vehicle mileage.
        service (str | None): Vehicle service.
        category (str | None): Spending category.
    """
    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO amounts"
            " (doc_id, kind, party, date, amount_cents, odometer, service, category)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (doc_id, kind, party, date, cents, odometer, service, category),
        )


def delete_amount(conn: sqlite3.Connection, doc_id: str) -> None:
    """Remove a document's money."""
    with conn:
        conn.execute("DELETE FROM amounts WHERE doc_id = ?", (doc_id,))


def delete_document(conn: sqlite3.Connection, doc_id: str) -> None:
    """Remove a document and every row that belongs to it. Files on disk are kept.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_id (str): Document to remove.
    """
    page_ids = [r[0] for r in conn.execute("SELECT page_id FROM pages WHERE doc_id = ?", (doc_id,))]
    marks = ", ".join("?" * len(page_ids))
    with conn:
        if page_ids:
            conn.execute(f"DELETE FROM pages_fts WHERE page_id IN ({marks})", page_ids)
            conn.execute(f"DELETE FROM page_text WHERE page_id IN ({marks})", page_ids)
            conn.execute(f"DELETE FROM jobs WHERE target_id IN ({marks})", page_ids)
        for table in ("tags", "people", "amounts", "chunks", "pages"):
            conn.execute(f"DELETE FROM {table} WHERE doc_id = ?", (doc_id,))
        conn.execute("DELETE FROM jobs WHERE target_id = ?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE doc_id = ?", (doc_id,))
