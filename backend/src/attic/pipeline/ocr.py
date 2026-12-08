"""Extract text for each page: the PDF's own text layer when it has one, else Apple Vision OCR.

Works through pending `ocr` jobs queued by ingest. Every result is kept in
`page_text` (never overwritten by a different engine/version), the newest is
marked active, and the active text is what goes into the FTS5 keyword index.
"""

import sqlite3
import subprocess
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import docx
import objc
import pymupdf
import Vision
from Foundation import NSURL
from PIL import Image
from pptx import Presentation
from pptx.shapes.autoshape import Shape
from pptx.shapes.base import BaseShape
from pptx.shapes.graphfrm import GraphicFrame
from pptx.shapes.group import GroupShape

from attic.core import config
from attic.core.config import Paths
from attic.core.db import now
from attic.pipeline.code import notebook_text
from attic.pipeline.render import turn_page


@dataclass(frozen=True)
class PageText:
    """Text extracted from one page by one engine.

    Attributes:
        text (str): The page's text, one line per line found.
        engine (str): "pdf_text" (a PDF's own text layer), "docx" (`python-docx`), "pptx"
            (`python-pptx`, one slide), "textutil" (legacy .doc via macOS), "vision" (Apple
            Vision OCR), or "source" (a code file).
        confidence (float): 0-1. Always 1.0 for a PDF text layer.
        turn (int): Degrees to turn the page image clockwise so its text is upright: 0, 90,
            180, or 270. Only Vision sets it; a phone held flat often tags a photo upside down.
    """

    text: str
    engine: str
    confidence: float
    turn: int = 0


@dataclass(frozen=True)
class OcrResult:
    """Outcome of one OCR job.

    Attributes:
        source_filename (str): Original name of the raw file the page came from.
        page_no (int): 1-based page number within that raw file.
        status (str): "done" or "error".
        engine (str | None): Engine that produced the text; None on error.
        confidence (float | None): Page confidence; None on error.
        chars (int): Length of the extracted text.
        error (str | None): Why extraction failed; set only on error.
    """

    source_filename: str
    page_no: int
    status: str
    engine: str | None = None
    confidence: float | None = None
    chars: int = 0
    error: str | None = None


# --- start private functions ---


def _pdf_text(pdf: Path, page_no: int) -> str:
    """Read the text layer of one PDF page.

    Args:
        pdf (Path): PDF file.
        page_no (int): 1-based page number.

    Returns:
        str: The page's embedded text, stripped; empty if it has none.
    """
    with pymupdf.open(pdf) as doc:
        return str(doc[page_no - 1].get_text()).strip()


def _source_text(source: Path) -> str:
    """Read a source file as text; a notebook is reduced to its code and markdown cells.

    Args:
        source (Path): Source file.

    Returns:
        str: The file's text, cut to `CODE_MAX_BYTES` characters (a notebook can be large
            even after its outputs are dropped).
    """
    is_notebook = source.suffix.lower() == ".ipynb"
    text = notebook_text(source) if is_notebook else source.read_text(errors="replace")
    return text.strip()[: config.CODE_MAX_BYTES]


def _shape_lines(shapes: Iterable[BaseShape]) -> list[str]:
    """Collect the text from slide shapes: text frames, table rows, and grouped shapes.

    Args:
        shapes (Iterable[BaseShape]): A slide's (or group's) shapes.

    Returns:
        list[str]: One entry per paragraph or table row, in reading order of the shapes.
    """
    lines: list[str] = []
    for shape in shapes:
        if isinstance(shape, GroupShape):
            lines.extend(_shape_lines(shape.shapes))
        elif isinstance(shape, Shape) and shape.has_text_frame:
            lines.extend(p.text.strip() for p in shape.text_frame.paragraphs)
        elif isinstance(shape, GraphicFrame) and shape.has_table:
            for row in shape.table.rows:
                lines.append("\t".join(cell.text.strip() for cell in row.cells))
    return lines


def _pptx_text(deck: Path, slide_no: int) -> str:
    """Read one slide's text, then its speaker notes, with `python-pptx`.

    Text inside pictures is not read.

    Args:
        deck (Path): .pptx file.
        slide_no (int): 1-based slide number.

    Returns:
        str: The slide's text, one paragraph or table row per line.
    """
    slide = Presentation(str(deck)).slides[slide_no - 1]
    lines = _shape_lines(slide.shapes)
    if slide.has_notes_slide:
        lines.append(slide.notes_slide.notes_text_frame.text.strip())
    return "\n".join(line for line in lines if line).strip()


def _docx_text(doc: Path) -> str:
    """Read a .docx file's text with `python-docx`.

    Page headers and footers come first, since a student's name or a running head
    lives there and `python-docx` keeps it out of `paragraphs`. Table cells are
    included after the paragraphs for the same reason: a lab report's data would
    otherwise be lost. Header text repeated across sections is kept once.

    Args:
        doc (Path): .docx file.

    Returns:
        str: The document's text, one paragraph or table row per line.
    """
    document = docx.Document(str(doc))
    lines: list[str] = []
    for section in document.sections:
        for part in (
            section.header,
            section.first_page_header,
            section.even_page_header,
            section.footer,
            section.first_page_footer,
            section.even_page_footer,
        ):
            lines.extend(p.text.strip() for p in part.paragraphs if p.text.strip() not in lines)
    lines.extend(p.text.strip() for p in document.paragraphs)
    for table in document.tables:
        for row in table.rows:
            lines.append("\t".join(cell.text.strip() for cell in row.cells))
    return "\n".join(line for line in lines if line).strip()


def _doc_text(doc: Path) -> str:
    """Read a legacy .doc file's text with macOS `textutil`.

    `python-docx` cannot open the pre-2007 binary format, and no portable library
    reads it well, so this one path is macOS-only.

    Args:
        doc (Path): .doc file.

    Returns:
        str: The document's text.

    Raises:
        RuntimeError: If `textutil` is missing or cannot read the file.
    """
    if not Path(config.TEXTUTIL).exists():
        raise RuntimeError(f"reading {config.DOC_SUFFIX} needs macOS {config.TEXTUTIL}; re-save as .docx")
    result = subprocess.run(
        [config.TEXTUTIL, "-convert", "txt", "-stdout", str(doc)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"textutil failed: {result.stderr.strip() or result.returncode}")
    return result.stdout.strip()


def _turn(votes: dict[int, int]) -> int:
    """Pick the turn most of the text agrees on; 0 when there is no text."""
    return max(votes, key=lambda t: votes[t]) if any(votes.values()) else 0


def _vision_text(image: Path) -> PageText:
    """Run Apple Vision OCR on a page image, and find which way up the page is.

    The page confidence is the average of the per-line confidences, weighted by line
    length so a long, well-read line counts for more than a stray two-letter fragment.

    Vision reads text in any orientation and reports each line's corners. The direction
    from a line's bottom edge to its top edge shows where "up" is for that line; the
    page's turn is the one most characters agree on.

    Args:
        image (Path): Page image.

    Returns:
        PageText: Recognized lines joined with newlines, engine "vision", and the turn.

    Raises:
        RuntimeError: If Vision fails to process the image.
    """
    with Image.open(image) as im:
        width, height = im.size
    with objc.autorelease_pool():
        request = Vision.VNRecognizeTextRequest.alloc().init()
        request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        request.setRecognitionLanguages_(list(config.OCR_LANGUAGES))
        handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(
            NSURL.fileURLWithPath_(str(image)), None
        )
        ok, error = handler.performRequests_error_([request], None)
        if not ok:
            raise RuntimeError(f"Vision failed on {image.name}: {error}")

        lines: list[tuple[str, float]] = []
        votes = {0: 0, 90: 0, 180: 0, 270: 0}
        for observation in request.results() or []:
            text = str(observation.topCandidates_(1)[0].string())
            lines.append((text, float(observation.confidence())))
            top, bottom = observation.topLeft(), observation.bottomLeft()
            # Vision's coordinates are normalized with y pointing up; scale to pixels so
            # the comparison isn't skewed by the page's aspect ratio.
            dx, dy = (top.x - bottom.x) * width, (top.y - bottom.y) * height
            if abs(dy) >= abs(dx):
                votes[0 if dy > 0 else 180] += len(text)
            else:
                votes[90 if dx < 0 else 270] += len(text)

    chars = sum(len(text) for text, _ in lines)
    confidence = sum(len(text) * conf for text, conf in lines) / chars if chars else 0.0
    return PageText("\n".join(text for text, _ in lines), "vision", confidence, _turn(votes))


def _store_text(conn: sqlite3.Connection, paths: Paths, job: sqlite3.Row, result: PageText) -> None:
    """Save extracted text to disk, `page_text`, and FTS, and mark the job done.

    If Vision found the page upside down or sideways, its image and thumbnail are
    turned upright first. The document's index job is set back to pending, since its
    chunks were built from the text this replaces.

    All database writes happen in one transaction, so a crash leaves the job
    pending rather than half-recorded.

    Args:
        conn (sqlite3.Connection): Open archive database.
        paths (Paths): Archive locations.
        job (sqlite3.Row): Pending job joined with its page (see `run_ocr`).
        result (PageText): Text to store.
    """
    version = config.OCR_STAGE_VERSION
    text_path = f"derived/{job['raw_sha256']}/p{job['raw_page_no']:03d}.{result.engine}.v{version}.md"
    out = paths.archive / text_path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(result.text + "\n")
    phash = None
    if result.turn and job["image_path"]:
        phash = turn_page(paths.archive, job["image_path"], job["thumb_path"], result.turn)

    ts = now()
    with conn:
        if phash is not None:
            conn.execute("UPDATE pages SET phash = ? WHERE page_id = ?", (phash, job["page_id"]))
        conn.execute("UPDATE page_text SET is_active = 0 WHERE page_id = ?", (job["page_id"],))
        conn.execute(
            "INSERT OR REPLACE INTO page_text"
            " (page_id, engine, version, confidence, text_path, is_active, created_at)"
            " VALUES (?, ?, ?, ?, ?, 1, ?)",
            (job["page_id"], result.engine, version, result.confidence, text_path, ts),
        )
        conn.execute("DELETE FROM pages_fts WHERE page_id = ?", (job["page_id"],))
        conn.execute(
            "INSERT INTO pages_fts (text, page_id, doc_id) VALUES (?, ?, ?)",
            (result.text, job["page_id"], job["doc_id"]),
        )
        # Chunks are built from this text, so new text means the document needs re-indexing.
        conn.execute(
            "UPDATE jobs SET status = 'pending', updated_at = ? WHERE target_id = ? AND stage = ?",
            (ts, job["doc_id"], config.INDEX_STAGE),
        )
        conn.execute(
            "UPDATE jobs SET status = 'done', error = NULL, updated_at = ? WHERE job_id = ?",
            (ts, job["job_id"]),
        )


# --- end private functions ---


def extract_text(paths: Paths, raw_path: str, raw_page_no: int, image_path: str | None) -> PageText:
    """Get a page's text, preferring a file's own text over OCR.

    Args:
        paths (Paths): Archive locations.
        raw_path (str): Raw file, relative to `archive/`.
        raw_page_no (int): 1-based page number within the raw file.
        image_path (str | None): Rendered page image, relative to `archive/`; None for a
            page with no image, such as a Word file LibreOffice could not convert.

    Returns:
        PageText: The extracted text and which engine produced it.
    """
    suffix = Path(raw_path).suffix.lower()
    if suffix in config.CODE_SUFFIXES:
        return PageText(_source_text(paths.archive / raw_path), "source", 1.0)
    if suffix == config.PPTX_SUFFIX:
        return PageText(_pptx_text(paths.archive / raw_path, raw_page_no), "pptx", 1.0)
    if suffix in config.WORD_SUFFIXES and image_path is not None:
        # LibreOffice laid the file out as a PDF beside its page images: read this page from it.
        laid_out = paths.archive / Path(image_path).parent / config.WORD_PDF
        return PageText(_pdf_text(laid_out, raw_page_no), "pdf_text", 1.0)
    if suffix == config.DOCX_SUFFIX:
        return PageText(_docx_text(paths.archive / raw_path), "docx", 1.0)
    if suffix == config.DOC_SUFFIX:
        return PageText(_doc_text(paths.archive / raw_path), "textutil", 1.0)
    if raw_path.endswith(config.PDF_SUFFIX):
        layer = _pdf_text(paths.archive / raw_path, raw_page_no)
        # A page of a long book has no image, so a sparse text layer (a blank or chapter-title
        # page) is all there is; keep it rather than fail and block the whole book.
        if image_path is None or len("".join(layer.split())) >= config.TEXT_LAYER_MIN_CHARS:
            return PageText(layer, "pdf_text", 1.0)
    if image_path is None:
        raise RuntimeError(f"no page image to read text from: {raw_path}")
    return _vision_text(paths.archive / image_path)


def requeue_word(conn: sqlite3.Connection) -> int:
    """Mark every Word file's OCR job pending, so its text is read again.

    Use after improving how Word text is extracted; `run_ocr` then replaces the
    stored text, keyword index, and (via `_store_text`) re-queues indexing.

    Args:
        conn (sqlite3.Connection): Open archive database.

    Returns:
        int: Number of pages queued.
    """
    marks = ", ".join("?" * len(config.WORD_SUFFIXES))
    with conn:
        cur = conn.execute(
            "UPDATE jobs SET status = 'pending', error = NULL, updated_at = ?"
            " WHERE stage = ? AND version = ? AND target_id IN ("
            "   SELECT p.page_id FROM pages p JOIN raw_files r ON r.sha256 = p.raw_sha256"
            f"   WHERE lower(substr(r.raw_path, instr(r.raw_path, '.'))) IN ({marks}))",
            (now(), config.OCR_STAGE, config.OCR_STAGE_VERSION, *sorted(config.WORD_SUFFIXES)),
        )
    return cur.rowcount


def run_ocr(conn: sqlite3.Connection, paths: Paths) -> Iterator[OcrResult]:
    """Process every pending OCR job, yielding each result as soon as it's done.

    Failures are recorded on the job (status "error") and don't stop the run.

    Args:
        conn (sqlite3.Connection): Open archive database.
        paths (Paths): Archive locations.

    Yields:
        OcrResult: Outcome for each page, in the order the jobs were queued.
    """
    jobs = conn.execute(
        "SELECT j.job_id, p.page_id, p.doc_id, p.raw_sha256, p.raw_page_no, p.image_path,"
        " p.thumb_path, r.raw_path, r.source_filename"
        " FROM jobs j"
        " JOIN pages p ON p.page_id = j.target_id"
        " JOIN raw_files r ON r.sha256 = p.raw_sha256"
        " WHERE j.stage = ? AND j.version = ? AND j.status = 'pending'"
        " ORDER BY j.job_id",
        (config.OCR_STAGE, config.OCR_STAGE_VERSION),
    ).fetchall()

    for job in jobs:
        name, page_no = job["source_filename"], job["raw_page_no"]
        try:
            result = extract_text(paths, job["raw_path"], page_no, job["image_path"])
            _store_text(conn, paths, job, result)
        except Exception as e:
            with conn:
                conn.execute(
                    "UPDATE jobs SET status = 'error', error = ?, updated_at = ? WHERE job_id = ?",
                    (str(e), now(), job["job_id"]),
                )
            yield OcrResult(name, page_no, "error", error=str(e))
            continue
        yield OcrResult(name, page_no, "done", result.engine, result.confidence, len(result.text))


def reorient_pages(conn: sqlite3.Connection, paths: Paths) -> Iterator[tuple[str, int, int]]:
    """Turn upright every stored page image that Vision read upside down or sideways.

    For pages OCR'd before orientation was checked. Only the page image, thumbnail,
    and image hash change: Vision read the text correctly in any orientation, so the
    text and the search index stay as they are. Originals in `archive/raw/` are not
    touched.

    Args:
        conn (sqlite3.Connection): Open archive database.
        paths (Paths): Archive locations.

    Yields:
        tuple[str, int, int]: Source file name, page number, and the turn applied (0 if
            the page was already upright), for each page checked.
    """
    pages = conn.execute(
        "SELECT p.page_id, p.raw_page_no, p.image_path, p.thumb_path, r.source_filename"
        " FROM pages p JOIN raw_files r ON r.sha256 = p.raw_sha256"
        " JOIN page_text t ON t.page_id = p.page_id AND t.is_active = 1"
        " WHERE t.engine = 'vision' AND p.image_path IS NOT NULL ORDER BY r.source_filename, p.raw_page_no"
    ).fetchall()
    for page in pages:
        turn = _vision_text(paths.archive / page["image_path"]).turn
        if turn:
            phash = turn_page(paths.archive, page["image_path"], page["thumb_path"], turn)
            with conn:
                conn.execute("UPDATE pages SET phash = ? WHERE page_id = ?", (phash, page["page_id"]))
        yield page["source_filename"], page["raw_page_no"], turn
