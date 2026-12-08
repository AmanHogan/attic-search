"""Filesystem layout and tunable settings."""

import os
from dataclasses import dataclass
from pathlib import Path

RENDER_DPI = 300
"""Resolution (dots per inch) for rendering PDF pages to PNG."""

SLIDE_DPI = 120
"""Resolution for slide images: a 13.3-inch slide comes out about 1,600 pixels wide."""

WORD_DPI = 150
"""Resolution for Word pages: their text comes from the PDF, so the image is only for viewing."""

SOFFICE = "soffice"
"""LibreOffice's command-line program, which converts PowerPoint and Word files to PDF for rendering."""

OFFICE_CONVERT_TIMEOUT = 180
"""Seconds LibreOffice may take to convert one file before it is given up on."""

WORD_PDF = "document.pdf"
"""PDF that LibreOffice makes from a Word file, kept beside its page images for OCR to read."""

THUMB_WIDTH = 400
"""Width in pixels of generated page thumbnails."""

PDF_SUFFIX = ".pdf"
"""File extension for PDFs, which are rendered page by page."""

IMAGE_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"})
"""File extensions for photos/images, which are used directly as a single page."""

DOCX_SUFFIX = ".docx"
"""Modern Word format (zipped XML), read with `python-docx` on any platform."""

DOC_SUFFIX = ".doc"
"""Pre-2007 Word format (binary OLE), which only macOS `textutil` can read here."""

WORD_SUFFIXES = frozenset({DOCX_SUFFIX, DOC_SUFFIX})
"""Word files: rendered page by page through LibreOffice, or kept as one page of text if that fails."""

PPTX_SUFFIX = ".pptx"
"""PowerPoint decks: one page per slide, rendered through LibreOffice."""

INGEST_SUFFIXES = IMAGE_SUFFIXES | WORD_SUFFIXES | {PDF_SUFFIX, PPTX_SUFFIX}
"""Every file type `attic ingest` accepts."""

LONG_PDF_MIN_PAGES = 20
"""A PDF this long with a text layer is a textbook: only its first pages are rendered."""

LONG_PDF_RENDER_PAGES = 3
"""How many leading pages of a textbook PDF get a PNG and thumbnail."""

CODE_SUFFIXES = frozenset(
    {
        ".c",
        ".h",
        ".cpp",
        ".hpp",
        ".s",
        ".asm",
        ".cs",
        ".m",
        ".py",
        ".java",
        ".js",
        ".jsx",
        ".ts",
        ".tsx",
        ".php",
        ".html",
        ".css",
        ".lpr",
        ".pas",
        ".sql",
        ".sh",
        ".md",
        ".ipynb",
    }
)
"""Source files `attic scan-code` picks up; compiled output and data files are left out."""

CODE_SKIP_DIRS = frozenset(
    {
        "node_modules",
        ".git",
        "__pycache__",
        ".venv",
        "venv",
        "vendor",
        "target",
        "build",
        "dist",
        "out",
        "bin",
        "obj",
        ".idea",
        ".vscode",
        ".ipynb_checkpoints",
        "__MACOSX",
        ".next",
        ".gradle",
    }
)
"""Folder names never entered inside a code project: dependencies, build output, editor state."""

CODE_MAX_BYTES = 200_000
"""Code files larger than this are skipped: they are almost always generated or data."""

CODE_PROJECT_MARKERS = frozenset(
    {".git", "Makefile", "makefile", "package.json", "pyproject.toml", "pom.xml", "CMakeLists.txt"}
)
"""A folder holding one of these is a single project, nested folders and all."""

PROJECT_MAX_CHARS = 6_000
"""Most characters of context the model sees when describing a code project."""

PROJECT_TREE_FILES = 80
"""Most file paths shown to the model when it describes a project."""

PROJECT_HEAD_FILES = 6
"""How many of a project's main source files the model sees the start of."""

PROJECT_HEAD_LINES = 40
"""Lines shown from the start of each main file."""

PROJECT_MAIN_NAMES = frozenset({"main", "index", "app", "server", "run", "__main__"})
"""File names (without extension) that are read first when describing a project."""

COURSE_TITLES = {
    "5331": "database systems",
    "5334": "data mining",
    "6363": "machine learning",
    "6367": "computer vision",
    "6369": "reinforcement learning",
}
"""UTA course numbers to subject, added as tags to a project whose folder is named `cse-NNNN`."""

IMAGE_MIN_SIDE = 300
"""Images smaller than this (shortest side, pixels) are skipped when sweeping the inbox: icons and sprites."""

INBOX_SKIP_PREFIXES = ("~$", ".")
"""Filename prefixes ignored in the inbox: Word lock files and dotfiles such as .DS_Store."""

INBOX_SKIP_DIRS = frozenset(
    {
        "node_modules",
        ".git",
        "dist",
        "build",
        "public",
        "static",
        "assets",
        "__pycache__",
        ".venv",
        "venv",
        "target",
    }
)
"""Folder names skipped anywhere under the inbox: code projects and their bundled images."""

TEXTUTIL = "/usr/bin/textutil"
"""macOS tool used only for legacy .doc, which no portable library reads."""

OCR_STAGE = "ocr"
"""Job stage name for per-page text extraction."""

OCR_STAGE_VERSION = 1
"""Version of the OCR stage; bump to re-run OCR on every page."""

OCR_LANGUAGES = ("en-US",)
"""Languages Apple Vision should expect, most likely first."""

TEXT_LAYER_MIN_CHARS = 20
"""Minimum non-whitespace characters for a PDF's own text layer to be used instead of OCR."""

EXTRACT_STAGE = "extract"
"""Job stage name for per-document metadata extraction."""

EXTRACT_STAGE_VERSION = 6
"""Version of the extract stage; bump to re-run extraction on every document."""

EXTRACT_MODEL = "qwen2.5vl:7b"
"""Vision model used only during ingestion: captions photos and returns document metadata."""

EXTRACT_WORKERS = 3
"""Documents sent to the model at once; Ollama needs OLLAMA_NUM_PARALLEL at least this to overlap them."""

EXTRACT_NUM_CTX = 4096
"""Context window (tokens) per extraction call; fits the 4000-character input, prompt and answer."""

CAPTION_MAX_SIDE = 1024
"""Photos are shrunk to this many pixels on the long side before captioning; this keeps the call fast."""

EXTRACT_FAST_MODEL = "qwen2.5:3b"
"""Small text-only model for `attic extract --fast` (non-financial text only): about twice as fast."""

EXTRACT_MAX_CHARS = 4_000
"""Longest document text sent to the model; longer documents are cut off."""

CAPTION_MAX_CHARS = 120
"""Documents with less text than this are captioned by the vision model, so they can still be found."""

INDEX_STAGE = "index"
"""Job stage name for per-document chunking and embedding."""

INDEX_STAGE_VERSION = 2
"""Version of the index stage; bump to re-chunk and re-embed every document."""

EMBED_MODEL = "nomic-embed-text"
"""Ollama embedding model used for both documents and search queries."""

EMBED_DOC_PREFIX = "search_document: "
"""Prefix nomic-embed-text expects on text being stored for search."""

EMBED_QUERY_PREFIX = "search_query: "
"""Prefix nomic-embed-text expects on a search query."""

CHUNK_MAX_CHARS = 2_000
"""Longest chunk of page text; longer pages are split into several chunks."""

CHUNK_OVERLAP_CHARS = 200
"""Text repeated at the start of the next chunk so a sentence isn't cut in half."""

SEARCH_CANDIDATES = 50
"""How many pages each of keyword and meaning search contribute before merging."""

DOC_SEARCH_PAGES = 2_000
"""How many pages each of keyword and meaning search rank when searching for documents.

Deep enough that a 500-page book can't fill the list on its own: each list is
collapsed to documents (best page each) before the lists are merged.
"""

DOC_RRF_DEPTH = 30
"""How many documents from each collapsed list reciprocal rank fusion looks at."""

RRF_K = 60
"""Reciprocal rank fusion constant: higher values flatten the gap between top ranks."""

RRF_DEPTH = 10
"""How far down each ranking reciprocal rank fusion looks.

Keyword and meaning searches return lists of very different lengths: FTS5 finds
only what matches, while the embedding comparison always fills up to
`SEARCH_CANDIDATES`. Without a shared cutoff, a page that FTS5 matched on a
common substring scores from both lists and outranks the best semantic match,
which scores from one.
"""

ASK_MODEL = "qwen2.5-coder:14b"
"""Text model for questions and chat: routes, writes SQL, grades, and writes answers."""

CHAT_REWRITE_MODEL = ASK_MODEL
"""Model that rewrites a chat follow-up into a standalone question: the same model as chat."""

CHAT_HISTORY_TURNS = 3
"""How many earlier question/answer pairs the rewrite sees."""

CHAT_TITLE_CHARS = 60
"""A new chat is titled with its first question, cut to this many characters."""

CHAT_DEFAULT_TITLE = "New chat"
"""Title of a chat that has no messages yet."""

ASK_NUM_CTX = 16_384
"""Context window (tokens) for the question-answering model.

Ollama's default is a few thousand tokens and it cuts off longer prompts silently,
so every call sets this. Eight sources of `ASK_SOURCE_MAX_CHARS` fit with room to spare.
"""

ASK_SOURCES = 8
"""Most documents an answer may cite (matches first, then related ones)."""

ASK_SOURCE_MAX_CHARS = 2_500
"""Longest page text given to the model per source when it writes the answer."""

RAG_SEARCHES = 4
"""Most search wordings the model may plan for one question (the router's own wording included)."""

RAG_DOCS_PER_SEARCH = 15
"""Documents each search wording returns (best page each) before results are merged."""

RAG_DOCS = 15
"""Documents kept after merging searches (best page each); all of them are graded."""

RAG_GRADE_BATCH = 5
"""Documents graded per model call. A 7B model skips some when shown many at once."""

RAG_GRADE_CHARS = 700
"""Page text the grader sees per document: enough to tell a book from class notes."""

RAG_RETRIES = 1
"""Extra rounds of searching when grading finds no document that answers the question."""

EVAL_QUESTIONS = (
    "Can you find any school notes involving theoretical computer science?",
    "What projects did I write in C, C++, or C#?",
    "When was my last oil change?",
    "How much scholarship money did UTA give me?",
    "Do I have any records of medical shots?",
    "Can you look at any exams or tests I took in college?",
    "Which textbooks do I have about computer networking?",
)
"""Questions `attic eval` asks by default: ones that went wrong before, plus everyday ones."""

SQL_VIEWS = ("documents_v", "amounts_v")
"""The only views text-to-SQL may read (enforced by SQLite, not just the prompt)."""

SQL_MAX_ROWS = 50
"""Most result rows returned by a generated query (and shown to the model)."""

SQL_TIMEOUT_SECONDS = 5.0
"""A generated query running longer than this is cancelled."""

SQL_RETRIES = 2
"""How many times the model may fix a query that errored before falling back to RAG."""

SQL_SOURCES = 25
"""Most documents a SQL answer links to (rows that carry a doc_id)."""


@dataclass(frozen=True)
class Paths:
    """All archive locations, computed once from one home directory.

    Build with `get_paths()`, not the constructor directly, so every field
    stays consistent with `home`.

    Attributes:
        home (Path): Root directory containing `archive/` and `inbox/`.
        archive (Path): `home/archive`.
        raw (Path): Immutable original PDFs.
        pages (Path): Rendered page images.
        derived (Path): Per-page OCR/text output.
        thumbs (Path): Page thumbnails.
        db (Path): SQLite database file.
        inbox (Path): Where scans are dropped for ingest.
        duplicates (Path): Where re-dropped duplicates are moved.
    """

    home: Path
    archive: Path
    raw: Path
    pages: Path
    derived: Path
    thumbs: Path
    db: Path
    inbox: Path
    duplicates: Path

    def ensure(self) -> None:
        """Create every archive and inbox directory that doesn't exist yet."""
        for d in (self.raw, self.pages, self.derived, self.thumbs, self.inbox, self.duplicates):
            d.mkdir(parents=True, exist_ok=True)


def find_home(start: Path) -> Path:
    """Find the archive home by looking for an `archive/` directory, here or above.

    This lets `attic` be run from anywhere in the project (`backend/`, say) and
    still use the one archive at the project root.

    Args:
        start (Path): Directory to start looking from.

    Returns:
        Path: The nearest directory containing `archive/`, else `start` itself.
    """
    for directory in (start, *start.parents):
        if (directory / "archive").is_dir():
            return directory
    return start


def get_paths(home: str | Path | None = None) -> Paths:
    """Resolve the archive home directory and every path derived from it.

    Args:
        home (str | Path | None): Explicit home directory. Falls back to
            `$ATTIC_HOME`, then the nearest directory at or above the current
            one that contains `archive/`, then the current directory.

    Returns:
        Paths: Archive locations rooted at the resolved home.
    """
    explicit = home or os.environ.get("ATTIC_HOME")
    home_dir = Path(explicit).resolve() if explicit else find_home(Path.cwd())
    archive = home_dir / "archive"
    inbox = home_dir / "inbox"
    return Paths(
        home=home_dir,
        archive=archive,
        raw=archive / "raw",
        pages=archive / "pages",
        derived=archive / "derived",
        thumbs=archive / "thumbs",
        db=archive / "archive.db",
        inbox=inbox,
        duplicates=inbox / "duplicates",
    )
