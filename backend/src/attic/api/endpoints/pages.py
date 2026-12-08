"""Page images and original PDFs, served from `archive/`."""

from fastapi import APIRouter
from fastapi.responses import FileResponse, RedirectResponse

from attic.core.dependencies import ArchivePaths, DbConn
from attic.services import page_service

router = APIRouter(tags=["pages"])
"""Routes under `/api/pages` and `/api/raw`."""


@router.get("/pages/{page_id}/image")
def get_page_image(conn: DbConn, paths: ArchivePaths, page_id: str) -> FileResponse:
    """Serve a page's full-size image."""
    return FileResponse(page_service.file_path(conn, paths, page_id, "image_path"))


@router.get("/pages/{page_id}/thumb")
def get_page_thumb(conn: DbConn, paths: ArchivePaths, page_id: str) -> FileResponse:
    """Serve a page's thumbnail."""
    return FileResponse(page_service.file_path(conn, paths, page_id, "thumb_path"))


@router.get("/pages/{page_id}/pdf")
def open_page_pdf(conn: DbConn, page_id: str) -> RedirectResponse:
    """Send the browser to the original PDF, scrolled to this page."""
    return RedirectResponse(page_service.pdf_url(conn, page_id))


@router.get("/raw/{name}")
def get_raw_pdf(paths: ArchivePaths, name: str) -> FileResponse:
    """Serve an original PDF inline, so the browser's viewer opens it."""
    return FileResponse(
        page_service.raw_pdf(paths, name), media_type="application/pdf", content_disposition_type="inline"
    )
