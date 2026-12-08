"""Read and correct documents."""

from typing import Annotated

from fastapi import APIRouter, Query

from attic.core.dependencies import ArchivePaths, DbConn
from attic.repositories.document_repository import SortKey
from attic.schemas.document import (
    AmountPatch,
    DocumentDetail,
    DocumentList,
    DocumentPatch,
    MergeRequest,
    MergeResponse,
    StatusResponse,
)
from attic.services import document_service

router = APIRouter(prefix="/documents", tags=["documents"])
"""Routes under `/api/documents`."""


@router.get("")
def list_documents(
    conn: DbConn,
    doc_type: str | None = None,
    year: int | None = None,
    has_amount: bool | None = None,
    sort: SortKey = "date",
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentList:
    """List documents with their money and page count, newest first by default."""
    return document_service.list_documents(conn, doc_type, year, has_amount, sort, limit, offset)


@router.post("/merge")
def merge_documents(conn: DbConn, request: MergeRequest) -> MergeResponse:
    """Combine documents into one, for pages of the same item photographed separately."""
    return document_service.merge(conn, request.doc_ids)


@router.get("/{doc_id}")
def get_document(conn: DbConn, paths: ArchivePaths, doc_id: str) -> DocumentDetail:
    """One document in full: its facts, money, tags, people, and every page with its text."""
    return document_service.get_document(conn, paths, doc_id)


@router.patch("/{doc_id}")
def update_document(conn: DbConn, doc_id: str, patch: DocumentPatch) -> StatusResponse:
    """Correct a document's facts. Only the fields sent are changed."""
    document_service.update_document(conn, doc_id, patch)
    return StatusResponse()


@router.delete("/{doc_id}")
def delete_document(conn: DbConn, doc_id: str) -> StatusResponse:
    """Remove a document and its pages from the database. Files on disk are kept."""
    document_service.delete_document(conn, doc_id)
    return StatusResponse()


@router.put("/{doc_id}/amount")
def set_amount(conn: DbConn, doc_id: str, amount: AmountPatch) -> StatusResponse:
    """Set the money on a document, replacing whatever was there."""
    document_service.set_amount(conn, doc_id, amount)
    return StatusResponse()


@router.delete("/{doc_id}/amount")
def remove_amount(conn: DbConn, doc_id: str) -> StatusResponse:
    """Remove the money from a document."""
    document_service.remove_amount(conn, doc_id)
    return StatusResponse()
