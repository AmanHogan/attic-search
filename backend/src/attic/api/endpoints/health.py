"""Liveness check."""

from fastapi import APIRouter

from attic.schemas.document import StatusResponse

router = APIRouter(tags=["health"])
"""Routes under `/api/health`."""


@router.get("/health")
def health() -> StatusResponse:
    """Answer when the API is up, whether or not an archive exists."""
    return StatusResponse()
