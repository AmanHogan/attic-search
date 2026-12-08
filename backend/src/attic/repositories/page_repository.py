"""SQL for where a page's files live."""

import sqlite3
from typing import Literal

PageFile = Literal["image_path", "thumb_path"]
"""Which of a page's image files to look up."""


def get_file_path(conn: sqlite3.Connection, page_id: str, column: PageFile) -> sqlite3.Row | None:
    """A page's image or thumbnail path, relative to `archive/`.

    Args:
        conn (sqlite3.Connection): Open archive database.
        page_id (str): The page.
        column (PageFile): Which file.

    Returns:
        sqlite3.Row | None: A row with `path` (None for a page without an image), or None if
            there is no such page.
    """
    row: sqlite3.Row | None = conn.execute(
        f"SELECT {column} AS path FROM pages WHERE page_id = ?", (page_id,)
    ).fetchone()
    return row


def get_source(conn: sqlite3.Connection, page_id: str) -> sqlite3.Row | None:
    """The original file a page came from, and the page's number in it.

    Args:
        conn (sqlite3.Connection): Open archive database.
        page_id (str): The page.

    Returns:
        sqlite3.Row | None: A row with `raw_path` and `raw_page_no`, or None if there is no such page.
    """
    row: sqlite3.Row | None = conn.execute(
        "SELECT r.raw_path, p.raw_page_no FROM pages p JOIN raw_files r ON r.sha256 = p.raw_sha256"
        " WHERE p.page_id = ?",
        (page_id,),
    ).fetchone()
    return row
