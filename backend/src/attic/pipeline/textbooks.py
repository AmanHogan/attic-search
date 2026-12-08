"""Find published books already in the archive and give them the `textbook` type.

The `textbook` type arrived in schema v11. Before it, books were filed under
whatever type fit best (`other`, `record`, `schoolwork`, ...), which let them
crowd out the user's own notes in search. Page count alone can't tell a book from
a long set of class notes, so the model reads each candidate's first pages and decides.

Only the type changes. Title, dates, tags, and summary stay as they are, and
nothing is saved until the caller applies the proposals.
"""

import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass

from pydantic import BaseModel

from attic.core import config, llm

RETYPE_FROM = ("other", "record", "letter", "program", "schoolwork", "note")
"""Types a book may have been filed under; documents of any other type are left alone."""

BOOK_PAGES = 3
"""Leading pages of a candidate that the model reads."""

BOOK_PAGE_CHARS = 1_500
"""Most characters of each of those pages."""

BOOK_PROMPT = """You decide whether a PDF in a student's personal archive is a published book.

A published book has an author or authors, a publisher, and often an edition, an ISBN, a \
copyright page, a preface, or a table of contents with numbered chapters. Examples: a \
university textbook, a programming guide, a training manual sold by a publisher.

It is NOT a published book if it is the student's own notes, a teacher's lecture slides or \
handouts, a course packet of slides, a syllabus, or a collection of assignments, even when it \
is long.

Answer is_book, and give a reason of at most 15 words."""
"""System prompt for telling a published book from long class material."""


class BookCheck(BaseModel):
    """The model's decision on one candidate.

    Attributes:
        is_book (bool): True if the PDF is a published book.
        reason (str): Why, in a few words.
    """

    is_book: bool
    reason: str


@dataclass(frozen=True)
class Proposal:
    """One candidate and the model's decision on it.

    Attributes:
        doc_id (str): The document.
        title (str | None): Its title.
        doc_type (str | None): Its current type.
        source_filename (str): Original file name.
        page_count (int): Pages in the PDF.
        is_book (bool): True if it should become `textbook`.
        reason (str): The model's reason.
    """

    doc_id: str
    title: str | None
    doc_type: str | None
    source_filename: str
    page_count: int
    is_book: bool
    reason: str


# --- start private functions ---


def _candidates(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """List documents that are long PDFs and have a type a book may hide under.

    Scanned books count too: their OCR text is enough for the model to judge.

    Args:
        conn (sqlite3.Connection): Open archive database.

    Returns:
        list[sqlite3.Row]: Rows with doc_id, title, doc_type, source_filename, page_count.
    """
    marks = ", ".join("?" * len(RETYPE_FROM))
    return conn.execute(
        "SELECT d.doc_id, d.title, d.doc_type, r.source_filename, r.page_count"
        " FROM documents d JOIN pages p ON p.doc_id = d.doc_id AND p.page_no = 1"
        " JOIN raw_files r ON r.sha256 = p.raw_sha256"
        f" WHERE d.doc_type IN ({marks}) AND r.page_count >= ? AND lower(r.raw_path) LIKE '%.pdf'"
        " ORDER BY r.page_count DESC",
        (*RETYPE_FROM, config.LONG_PDF_MIN_PAGES),
    ).fetchall()


def _first_pages(conn: sqlite3.Connection, doc_id: str) -> str:
    """Return the text of a document's first pages, each cut to `BOOK_PAGE_CHARS`.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_id (str): The document.

    Returns:
        str: The pages, separated by page markers.
    """
    rows = conn.execute(
        "SELECT p.page_no, f.text FROM pages p LEFT JOIN pages_fts f ON f.page_id = p.page_id"
        " WHERE p.doc_id = ? ORDER BY p.page_no LIMIT ?",
        (doc_id, BOOK_PAGES),
    ).fetchall()
    return "\n\n".join(
        f"--- page {row['page_no']} ---\n{' '.join((row['text'] or '').split())[:BOOK_PAGE_CHARS]}"
        for row in rows
    )


# --- end private functions ---


def propose_books(conn: sqlite3.Connection) -> Iterator[Proposal]:
    """Ask the model about each candidate and yield its decision. Saves nothing.

    Args:
        conn (sqlite3.Connection): Open archive database.

    Yields:
        Proposal: One per candidate, longest PDFs first.
    """
    for row in _candidates(conn):
        user = (
            f"File name: {row['source_filename']}\nTitle: {row['title'] or 'unknown'}\n"
            f"Pages: {row['page_count']}\n\n{_first_pages(conn, row['doc_id'])}"
        )
        check = llm.chat(BOOK_PROMPT, user, BookCheck)
        yield Proposal(
            row["doc_id"],
            row["title"],
            row["doc_type"],
            row["source_filename"],
            row["page_count"],
            check.is_book,
            check.reason,
        )


def apply_books(conn: sqlite3.Connection, doc_ids: list[str]) -> None:
    """Set these documents' type to `textbook` and queue them to be indexed again.

    The chunk header carries the type, so search only sees the new type after `attic index`.

    Args:
        conn (sqlite3.Connection): Open archive database.
        doc_ids (list[str]): Documents to change.
    """
    ids = [(d,) for d in doc_ids]
    with conn:
        conn.executemany("UPDATE documents SET doc_type = 'textbook' WHERE doc_id = ?", ids)
        conn.executemany(
            "UPDATE jobs SET status = 'pending' WHERE target_id = ? AND stage = ?",
            [(d, config.INDEX_STAGE) for d in doc_ids],
        )
