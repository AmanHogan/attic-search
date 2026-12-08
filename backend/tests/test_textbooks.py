import sqlite3
from collections.abc import Callable
from pathlib import Path

import pytest

from attic.core import config, llm
from attic.core.config import Paths
from attic.pipeline.ingest import ingest_file
from attic.pipeline.ocr import run_ocr
from attic.pipeline.textbooks import BookCheck, apply_books, propose_books


def add_doc(
    conn: sqlite3.Connection,
    paths: Paths,
    make_pdf: Callable[..., Path],
    name: str,
    pages: int,
    doc_type: str,
) -> str:
    """Ingest and OCR a text PDF, then give it a title and type as extraction would.

    Args:
        conn (sqlite3.Connection): Initialized test database.
        paths (Paths): Temporary archive locations.
        make_pdf (Callable[..., Path]): Writes a text PDF.
        name (str): File name, also used as the title.
        pages (int): Number of pages.
        doc_type (str): Type to give the document.

    Returns:
        str: The new document's ID.
    """
    result = ingest_file(conn, paths, make_pdf(paths.inbox / name, pages=pages, text="chapter text " * 5))
    assert result.doc_id is not None
    list(run_ocr(conn, paths))
    with conn:
        conn.execute(
            "UPDATE documents SET title = ?, doc_type = ? WHERE doc_id = ?", (name, doc_type, result.doc_id)
        )
    return result.doc_id


def test_long_pdfs_are_proposed_and_applied(
    paths: Paths, conn: sqlite3.Connection, make_pdf: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only long PDFs of a book-prone type are asked about, and applying changes only their type.

    Args:
        paths (Paths): Temporary archive locations.
        conn (sqlite3.Connection): Initialized test database.
        make_pdf (Callable[..., Path]): Writes a text PDF.
        monkeypatch (pytest.MonkeyPatch): Replaces the LLM.
    """
    long_pages = config.LONG_PDF_MIN_PAGES
    book = add_doc(conn, paths, make_pdf, "book.pdf", long_pages, "other")
    add_doc(conn, paths, make_pdf, "short.pdf", 2, "other")
    add_doc(conn, paths, make_pdf, "receipt.pdf", long_pages, "receipt")
    asked: list[str] = []

    def fake_chat(system: str, user: str, schema: type[BookCheck]) -> BookCheck:
        asked.append(user)
        return BookCheck(is_book=True, reason="has chapters")

    monkeypatch.setattr(llm, "chat", fake_chat)

    proposals = list(propose_books(conn))

    assert [p.doc_id for p in proposals] == [book]
    assert "File name: book.pdf" in asked[0] and "--- page 1 ---" in asked[0]
    assert conn.execute("SELECT doc_type FROM documents WHERE doc_id = ?", (book,)).fetchone()[0] == "other"

    apply_books(conn, [book])

    row = conn.execute("SELECT doc_type, title FROM documents WHERE doc_id = ?", (book,)).fetchone()
    assert tuple(row) == ("textbook", "book.pdf")
