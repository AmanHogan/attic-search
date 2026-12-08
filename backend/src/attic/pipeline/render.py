"""Turn raw files into page images: PNG + WebP thumbnail + perceptual hash per page.

PDFs are rendered page by page. PowerPoint and Word files are converted to PDF by
LibreOffice first. Images are already pages, so they are only rotated upright and
saved; they never go through a PDF.
"""

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import imagehash
import pymupdf
from PIL import Image, ImageOps

from attic.core import config


@dataclass(frozen=True)
class RenderedPage:
    """Output files and hash for one page.

    All three paths are None for pages that have text but no image: a Word or PowerPoint
    file LibreOffice could not convert, and pages of a long textbook PDF past the render limit.

    Attributes:
        raw_page_no (int): 1-based page number within the raw file (always 1 for images).
        image_path (str | None): Full-size PNG, relative to `archive/`.
        thumb_path (str | None): WebP thumbnail, relative to `archive/`.
        phash (str | None): Perceptual hash (hex) for near-duplicate detection.
    """

    raw_page_no: int
    image_path: str | None
    thumb_path: str | None
    phash: str | None


# --- start private functions ---


def _save_page(img: Image.Image, sha256: str, page_no: int, archive: Path, thumb_width: int) -> RenderedPage:
    """Save one page image, its thumbnail, and compute its perceptual hash.

    Args:
        img (Image.Image): Upright RGB page image.
        sha256 (str): Hash of the raw file; names the output directories.
        page_no (int): 1-based page number within the raw file.
        archive (Path): Archive root; output goes under `pages/` and `thumbs/`.
        thumb_width (int): Thumbnail width in pixels.

    Returns:
        RenderedPage: Paths and hash for the saved page.
    """
    name = f"p{page_no:03d}"
    page_dir = archive / "pages" / sha256
    thumb_dir = archive / "thumbs" / sha256
    page_dir.mkdir(parents=True, exist_ok=True)
    thumb_dir.mkdir(parents=True, exist_ok=True)

    img.save(page_dir / f"{name}.png", optimize=False)

    thumb = img.copy()
    thumb.thumbnail((thumb_width, thumb_width * 10))
    thumb.save(thumb_dir / f"{name}.webp", quality=80)

    return RenderedPage(
        raw_page_no=page_no,
        image_path=f"pages/{sha256}/{name}.png",
        thumb_path=f"thumbs/{sha256}/{name}.webp",
        phash=str(imagehash.phash(img)),
    )


def _office_pdf(src: Path, outdir: Path, export: str) -> Path:
    """Convert an Office file to PDF with LibreOffice.

    LibreOffice runs with its own throwaway profile in `outdir`, so it works while the
    LibreOffice app is open.

    Args:
        src (Path): The PowerPoint or Word file.
        outdir (Path): Empty temporary folder for the profile and the PDF.
        export (str): LibreOffice `--convert-to` target, such as "pdf".

    Returns:
        Path: The PDF in `outdir`.

    Raises:
        RuntimeError: If LibreOffice is missing, fails, or times out.
    """
    try:
        result = subprocess.run(
            [
                config.SOFFICE,
                f"-env:UserInstallation=file://{outdir}/profile",
                "--headless",
                "--convert-to",
                export,
                "--outdir",
                str(outdir),
                str(src),
            ],
            capture_output=True,
            text=True,
            timeout=config.OFFICE_CONVERT_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"LibreOffice could not convert {src.name}: {e}") from e
    pdf = outdir / f"{src.stem}.pdf"
    if result.returncode != 0 or not pdf.exists():
        raise RuntimeError(f"LibreOffice could not convert {src.name}: {result.stderr.strip()}")
    return pdf


# --- end private functions ---


def render_pdf(
    pdf: Path, sha256: str, archive: Path, dpi: int, thumb_width: int, max_pages: int | None = None
) -> list[RenderedPage]:
    """Render the pages of a PDF to PNGs and thumbnails.

    Existing output is overwritten, so re-running is safe. Pages past `max_pages`
    are not rendered; they come back with no image, like a text-native file's page.

    Args:
        pdf (Path): PDF to render.
        sha256 (str): Hash of the PDF; names the output directories.
        archive (Path): Archive root; output goes under `pages/` and `thumbs/`.
        dpi (int): Render resolution.
        thumb_width (int): Thumbnail width in pixels.
        max_pages (int | None): Render only this many leading pages; None renders all.

    Returns:
        list[RenderedPage]: One entry per page, in page order.
    """
    rendered = []
    with pymupdf.open(pdf) as doc:
        for n, page in enumerate(doc, start=1):
            if max_pages is not None and n > max_pages:
                rendered.append(RenderedPage(n, None, None, None))
                continue
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            rendered.append(_save_page(img, sha256, n, archive, thumb_width))
    return rendered


def render_image(image: Path, sha256: str, archive: Path, thumb_width: int) -> list[RenderedPage]:
    """Save a photo/image as a single page at its original resolution.

    Phones store rotation as EXIF metadata instead of rotating the pixels, so
    the image is rotated upright first; OCR needs text the right way up.

    Args:
        image (Path): Image to use as the page.
        sha256 (str): Hash of the image; names the output directories.
        archive (Path): Archive root; output goes under `pages/` and `thumbs/`.
        thumb_width (int): Thumbnail width in pixels.

    Returns:
        list[RenderedPage]: A single entry for the one page.
    """
    with Image.open(image) as im:
        upright = ImageOps.exif_transpose(im).convert("RGB")
    return [_save_page(upright, sha256, 1, archive, thumb_width)]


def turn_page(archive: Path, image_path: str, thumb_path: str | None, degrees: int) -> str:
    """Turn a stored page image clockwise, remake its thumbnail, and return its new hash.

    Args:
        archive (Path): Archive root.
        image_path (str): Page image, relative to `archive/`.
        thumb_path (str | None): Thumbnail, relative to `archive/`; remade if given.
        degrees (int): 90, 180, or 270, clockwise.

    Returns:
        str: Perceptual hash of the turned image.
    """
    with Image.open(archive / image_path) as im:
        turned = im.rotate(-degrees, expand=True)
    turned.save(archive / image_path, optimize=False)
    if thumb_path:
        thumb = turned.copy()
        thumb.thumbnail((config.THUMB_WIDTH, config.THUMB_WIDTH * 10))
        thumb.save(archive / thumb_path, quality=80)
    return str(imagehash.phash(turned))


def render_pptx(deck: Path, sha256: str, archive: Path, slides: int) -> list[RenderedPage]:
    """Render a PowerPoint deck's slides to PNGs and thumbnails, through LibreOffice.

    Hidden slides are included so slide numbers match the deck.

    Args:
        deck (Path): The .pptx file.
        sha256 (str): Hash of the deck; names the output directories.
        archive (Path): Archive root; output goes under `pages/` and `thumbs/`.
        slides (int): Slide count from python-pptx, to check the conversion against.

    Returns:
        list[RenderedPage]: One entry per slide, in order.

    Raises:
        RuntimeError: If LibreOffice is missing, fails, or produces a different number of pages.
    """
    export = 'pdf:impress_pdf_Export:{"ExportHiddenSlides":{"type":"boolean","value":"true"}}'
    with tempfile.TemporaryDirectory() as tmp:
        pdf = _office_pdf(deck, Path(tmp), export)
        with pymupdf.open(pdf) as doc:
            if doc.page_count != slides:
                raise RuntimeError(f"{deck.name}: {slides} slides but the PDF has {doc.page_count} pages")
        return render_pdf(pdf, sha256, archive, config.SLIDE_DPI, config.THUMB_WIDTH)


def render_word(doc: Path, sha256: str, archive: Path) -> list[RenderedPage]:
    """Lay out a Word file's pages through LibreOffice, and render them to PNGs and thumbnails.

    The PDF is kept as `pages/<sha256>/WORD_PDF`, so OCR can read each page's text from it.

    Args:
        doc (Path): The .docx or .doc file.
        sha256 (str): Hash of the file; names the output directories.
        archive (Path): Archive root; output goes under `pages/` and `thumbs/`.

    Returns:
        list[RenderedPage]: One entry per page, in order.

    Raises:
        RuntimeError: If LibreOffice is missing, fails, or produces an empty PDF.
    """
    with tempfile.TemporaryDirectory() as tmp:
        pdf = _office_pdf(doc, Path(tmp), "pdf")
        with pymupdf.open(pdf) as laid_out:
            if laid_out.page_count == 0:
                raise RuntimeError(f"LibreOffice made an empty PDF from {doc.name}")
        kept = archive / "pages" / sha256 / config.WORD_PDF
        kept.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(pdf, kept)
    return render_pdf(kept, sha256, archive, config.WORD_DPI, config.THUMB_WIDTH)
