"""Page images and the original PDFs they came from."""

import sqlite3
from pathlib import Path

from attic.core import config
from attic.core.config import Paths
from attic.core.exceptions import ResourceNotFoundError
from attic.repositories import page_repository
from attic.repositories.page_repository import PageFile


def file_path(conn: sqlite3.Connection, paths: Paths, page_id: str, column: PageFile) -> Path:
    """Where a page's image or thumbnail is on disk.

    Args:
        conn (sqlite3.Connection): Open archive database.
        paths (Paths): Archive locations.
        page_id (str): The page.
        column (PageFile): "image_path" or "thumb_path".

    Returns:
        Path: The file.

    Raises:
        ResourceNotFoundError: If the page is unknown, has no image (a text-only page such as
            a .docx), or its file is missing from disk.
    """
    row = page_repository.get_file_path(conn, page_id, column)
    if row is None:
        raise ResourceNotFoundError("Page", detail=page_id)
    if row["path"] is None:
        raise ResourceNotFoundError("Page image", detail=f"page {page_id} has no image")
    path = paths.archive / str(row["path"])
    if not path.exists():
        raise ResourceNotFoundError("Page image", detail=f"missing file {row['path']}")
    return path


def pdf_url(conn: sqlite3.Connection, page_id: str) -> str:
    """The URL of the original PDF, scrolled to this page.

    Args:
        conn (sqlite3.Connection): Open archive database.
        page_id (str): The page.

    Returns:
        str: `/api/raw/<file>#page=N`.

    Raises:
        ResourceNotFoundError: If the page is unknown or its original is not a PDF.
    """
    row = page_repository.get_source(conn, page_id)
    if row is None or not row["raw_path"].endswith(config.PDF_SUFFIX):
        raise ResourceNotFoundError("PDF", detail=f"no PDF for page {page_id}")
    return f"/api/raw/{Path(row['raw_path']).name}#page={row['raw_page_no']}"


def raw_pdf(paths: Paths, name: str) -> Path:
    """An original PDF in `archive/raw/`, by file name.

    Args:
        paths (Paths): Archive locations.
        name (str): File name only; paths are refused.

    Returns:
        Path: The PDF.

    Raises:
        ResourceNotFoundError: If the name is not a plain PDF file name or the file is missing.
    """
    path = paths.raw / name
    if Path(name).name != name or path.suffix != config.PDF_SUFFIX or not path.is_file():
        raise ResourceNotFoundError("File", detail=name)
    return path
