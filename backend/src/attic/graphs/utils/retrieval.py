"""Retrieval helpers for the search side of the graph: no model calls here.

`merge_searches` runs several wordings and keeps one page per document; `page_text`
and `label` describe a page for a prompt.
"""

import sqlite3
from collections import defaultdict

from attic.core import config
from attic.schemas.search import SearchHit
from attic.services.search_service import search_documents


def merge_searches(
    conn: sqlite3.Connection,
    queries: list[str],
    doc_type: str | None,
    year: int | None,
    exclude: set[str],
) -> list[SearchHit]:
    """Search every wording for documents and merge the rankings.

    Each wording returns documents, not pages (see `search_documents`), so a 500-page
    book takes one place in the list, the same as a one-page exam. The rankings are
    merged with reciprocal rank fusion; each document keeps the page from the wording
    that ranked it highest.

    Args:
        conn (sqlite3.Connection): Open archive database.
        queries (list[str]): Search wordings.
        doc_type (str | None): Only this document type (dropped for a wording that finds nothing).
        year (int | None): Only documents from this year (dropped likewise).
        exclude (set[str]): Doc IDs already graded in an earlier round.

    Returns:
        list[SearchHit]: Up to `RAG_DOCS` pages, one per document, best first.
    """
    scores: dict[str, float] = defaultdict(float)
    best: dict[str, tuple[int, SearchHit]] = {}  # doc ID -> (best rank seen, its hit)
    for query in queries:
        hits = search_documents(conn, query, doc_type, year, limit=config.RAG_DOCS_PER_SEARCH)
        if not hits and (doc_type or year):
            hits = search_documents(conn, query, limit=config.RAG_DOCS_PER_SEARCH)
        for rank, hit in enumerate(hits, start=1):
            if hit.doc_id in exclude:
                continue
            scores[hit.doc_id] += 1 / (config.RRF_K + rank)
            if hit.doc_id not in best or rank < best[hit.doc_id][0]:
                best[hit.doc_id] = (rank, hit)
    docs = sorted(scores, key=lambda doc_id: -scores[doc_id])[: config.RAG_DOCS]
    return [best[d][1].model_copy(update={"score": scores[d]}) for d in docs]


def page_text(conn: sqlite3.Connection, page_id: str, limit: int) -> str:
    """Return the start of a page's text.

    Args:
        conn (sqlite3.Connection): Open archive database.
        page_id (str): The page.
        limit (int): Most characters to return.

    Returns:
        str: The page text, cut to `limit`, or "" if the page has none.
    """
    row = conn.execute("SELECT text FROM pages_fts WHERE page_id = ?", (page_id,)).fetchone()
    return " ".join((row[0] if row else "").split())[:limit]


def label(hit: SearchHit) -> str:
    """Describe a page for a prompt: title, type, date, and page number.

    Args:
        hit (SearchHit): The page.

    Returns:
        str: E.g. "Oil change (receipt, 2024-03-05), page 1".
    """
    kind = hit.doc_type or "unknown"
    return f"{hit.title or 'Untitled'} ({kind}, {hit.date_start or 'undated'}), page {hit.page_no}"


def document_hits(conn: sqlite3.Connection, doc_ids: list[str]) -> list[SearchHit]:
    """Describe documents by their first page, for linking to them from a SQL answer.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_ids (list[str]): Documents, in the order to return them; repeats and unknown IDs
            are skipped.

    Returns:
        list[SearchHit]: One hit per document; `snippet` is the start of its summary.
    """
    hits: list[SearchHit] = []
    for doc_id in dict.fromkeys(doc_ids):
        row = conn.execute(
            "SELECT p.page_id, p.page_no, p.image_path, d.title, d.doc_type, d.doc_date_start,"
            " d.doc_date_end, d.summary, r.source_filename"
            " FROM pages p JOIN documents d ON d.doc_id = p.doc_id"
            " JOIN raw_files r ON r.sha256 = p.raw_sha256"
            " WHERE p.doc_id = ? ORDER BY p.page_no LIMIT 1",
            (doc_id,),
        ).fetchone()
        if row is None:
            continue
        hits.append(
            SearchHit(
                doc_id=doc_id,
                page_id=row["page_id"],
                page_no=row["page_no"],
                title=row["title"],
                doc_type=row["doc_type"],
                date_start=row["doc_date_start"],
                date_end=row["doc_date_end"],
                source_filename=row["source_filename"],
                image_path=row["image_path"],
                snippet=" ".join((row["summary"] or "").split())[:160],
                score=0.0,
                matched_by="sql",
            )
        )
    return hits
