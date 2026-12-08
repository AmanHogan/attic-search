"""Archive counts and the dropdown value lists."""

from fastapi import APIRouter

from attic.core.dependencies import DbConn
from attic.schemas.meta import Meta
from attic.schemas.stats import Stats
from attic.services import document_service

router = APIRouter(tags=["stats"])
"""Routes for `/api/stats` and `/api/meta`."""


@router.get("/stats")
def get_stats(conn: DbConn) -> Stats:
    """Counts for the dashboard: documents, pages, pending work, types, and years."""
    return document_service.get_stats(conn)


@router.get("/meta")
def get_meta() -> Meta:
    """The fixed value lists the UI offers in its dropdowns."""
    return document_service.get_meta()
