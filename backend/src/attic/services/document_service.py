"""Documents: list, read, correct, merge, and delete them."""

import sqlite3
from typing import get_args

from attic.core.config import Paths
from attic.core.exceptions import InvalidRequestError, ResourceNotFoundError
from attic.pipeline.extract import DocType, SpendCategory, VehicleService
from attic.pipeline.merge import merge_documents
from attic.repositories import document_repository as repo
from attic.repositories import stats_repository
from attic.repositories.document_repository import SortKey
from attic.schemas.document import (
    Amount,
    AmountKind,
    AmountPatch,
    DocumentDetail,
    DocumentList,
    DocumentPatch,
    DocumentRow,
    MergeResponse,
    Page,
)
from attic.schemas.meta import Meta
from attic.schemas.stats import JobCount, Stats, TypeCount, YearCount

# --- start private functions ---


def _require(conn: sqlite3.Connection, doc_id: str) -> None:
    """Raise unless the document exists.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_id (str): Document to check.

    Raises:
        ResourceNotFoundError: If there is no such document.
    """
    if not repo.exists(conn, doc_id):
        raise ResourceNotFoundError("Document", detail=doc_id)


# --- end private functions ---


def get_stats(conn: sqlite3.Connection) -> Stats:
    """Counts for the dashboard: documents, pages, pending work, types, and years.

    Args:
        conn (sqlite3.Connection): Open archive database.

    Returns:
        Stats: The counts.
    """
    return Stats(
        documents=stats_repository.count_rows(conn, "documents"),
        pages=stats_repository.count_rows(conn, "pages"),
        raw_files=stats_repository.count_rows(conn, "raw_files"),
        jobs=[JobCount(**dict(r)) for r in stats_repository.job_counts(conn)],
        doc_types=[TypeCount(**dict(r)) for r in stats_repository.type_counts(conn)],
        years=[YearCount(**dict(r)) for r in stats_repository.year_counts(conn)],
    )


def get_meta() -> Meta:
    """The fixed value lists the UI offers in its dropdowns."""
    return Meta(
        doc_types=list(get_args(DocType)),
        categories=list(get_args(SpendCategory)),
        services=list(get_args(VehicleService)),
        amount_kinds=list(get_args(AmountKind)),
    )


def list_documents(
    conn: sqlite3.Connection,
    doc_type: str | None,
    year: int | None,
    has_amount: bool | None,
    sort: SortKey,
    limit: int,
    offset: int,
) -> DocumentList:
    """One page of documents with their money and page count.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_type (str | None): Only this type.
        year (int | None): Only documents whose date range touches this year.
        has_amount (bool | None): True for only documents with money, False for only those without.
        sort (SortKey): "date" (newest first), "title", or "amount" (largest first).
        limit (int): Most rows.
        offset (int): Rows to skip.

    Returns:
        DocumentList: The total and this page of documents.
    """
    total, rows = repo.list_documents(conn, doc_type, year, has_amount, sort, limit, offset)
    return DocumentList(total=total, documents=[DocumentRow(**dict(r)) for r in rows])


def get_document(conn: sqlite3.Connection, paths: Paths, doc_id: str) -> DocumentDetail:
    """One document in full: its facts, money, tags, people, and every page with its text.

    Args:
        conn (sqlite3.Connection): Open archive database.
        paths (Paths): Archive locations, to read the page text files.
        doc_id (str): Document to read.

    Returns:
        DocumentDetail: The document.

    Raises:
        ResourceNotFoundError: If there is no such document.
    """
    document = repo.get_document(conn, doc_id)
    if document is None:
        raise ResourceNotFoundError("Document", detail=doc_id)
    pages = []
    for row in repo.list_pages(conn, doc_id):
        page = dict(row)
        text_path = page.pop("text_path")
        page["text"] = (paths.archive / text_path).read_text() if text_path else ""
        pages.append(Page(**page))
    amount = repo.get_amount(conn, doc_id)
    return DocumentDetail(
        **dict(document),
        amount=Amount(**dict(amount)) if amount else None,
        tags=repo.list_tags(conn, doc_id),
        people=repo.list_people(conn, doc_id),
        pages=pages,
    )


def update_document(conn: sqlite3.Connection, doc_id: str, patch: DocumentPatch) -> None:
    """Correct a document's facts. Only the fields sent are changed; the document is re-indexed.

    Tags are stored lowercase. Blank tags and people are dropped.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_id (str): Document to correct.
        patch (DocumentPatch): The corrections.

    Raises:
        ResourceNotFoundError: If there is no such document.
    """
    _require(conn, doc_id)
    sent = patch.model_fields_set
    fields: dict[str, repo.DocumentField] = {}
    for name in ("title", "doc_type", "date_start", "date_end", "summary", "caption"):
        if name in sent:
            fields[name] = getattr(patch, name)
    if "sensitive" in sent:
        fields["sensitive"] = None if patch.sensitive is None else int(patch.sensitive)
    tags = [t.strip().lower() for t in patch.tags if t.strip()] if patch.tags is not None else None
    people = [p.strip() for p in patch.people if p.strip()] if patch.people is not None else None
    repo.update_document(conn, doc_id, fields, tags, people)


def set_amount(conn: sqlite3.Connection, doc_id: str, amount: AmountPatch) -> None:
    """Set the money on a document, replacing whatever was there.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_id (str): Document to change.
        amount (AmountPatch): The money, in dollars.

    Raises:
        ResourceNotFoundError: If there is no such document.
    """
    _require(conn, doc_id)
    cents = round(amount.amount * 100) if amount.amount is not None else None
    repo.upsert_amount(
        conn,
        doc_id,
        amount.kind,
        amount.party,
        amount.date,
        cents,
        amount.odometer,
        amount.service,
        amount.category,
    )


def remove_amount(conn: sqlite3.Connection, doc_id: str) -> None:
    """Remove the money from a document, e.g. when it was picked up by mistake.

    Raises:
        ResourceNotFoundError: If there is no such document.
    """
    _require(conn, doc_id)
    repo.delete_amount(conn, doc_id)


def delete_document(conn: sqlite3.Connection, doc_id: str) -> None:
    """Remove a document and its pages from the database. The original file and images stay on disk.

    Raises:
        ResourceNotFoundError: If there is no such document.
    """
    _require(conn, doc_id)
    repo.delete_document(conn, doc_id)


def merge(conn: sqlite3.Connection, doc_ids: list[str]) -> MergeResponse:
    """Combine documents into one, for pages of the same item photographed separately.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_ids (list[str]): Documents in page order; the first one is kept.

    Returns:
        MergeResponse: The surviving document and its page count.

    Raises:
        InvalidRequestError: If the documents can't be merged.
    """
    try:
        doc_id, pages = merge_documents(conn, doc_ids)
    except ValueError as e:
        raise InvalidRequestError(detail=str(e)) from e
    return MergeResponse(doc_id=doc_id, pages=pages)
