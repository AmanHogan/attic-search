"""Keyword and meaning search over pages."""

from typing import Annotated

from fastapi import APIRouter, Query

from attic.core.dependencies import DbConn
from attic.schemas.search import SearchResponse
from attic.services.search_service import search

router = APIRouter(tags=["search"])
"""Routes under `/api/search`."""


@router.get("/search")
def get_search(
    conn: DbConn,
    q: str,
    doc_type: str | None = None,
    year: int | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> SearchResponse:
    """Find pages by keyword and meaning, best first."""
    return SearchResponse(hits=search(conn, q, doc_type, year, limit))
