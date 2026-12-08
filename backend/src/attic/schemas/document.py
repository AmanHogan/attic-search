"""Documents, their pages and money: what the API returns, and the corrections it accepts."""

from typing import Literal

from pydantic import BaseModel, Field

from attic.pipeline.extract import DocType, SpendCategory, VehicleService

AmountKind = Literal["receipt", "estimate", "award"]
"""Whether money on a document was paid, quoted, or received."""


class Amount(BaseModel):
    """The money on a document.

    Attributes:
        kind (str): "receipt" (paid), "estimate" (quoted), or "award" (received).
        party (str | None): Who was paid, or who paid you.
        date (str | None): Date of the payment, quote, or award.
        amount (float | None): Grand total in dollars.
        odometer (int | None): Vehicle mileage.
        service (str | None): What vehicle work this was.
        category (str | None): Spending category.
    """

    kind: str
    party: str | None
    date: str | None
    amount: float | None
    odometer: int | None
    service: str | None
    category: str | None


class DocumentRow(BaseModel):
    """One document in the list, with its money and page count.

    Attributes:
        doc_id (str): ULID.
        title (str | None): Title, if extracted.
        doc_type (str | None): Type, if extracted.
        date_start (str | None): Earliest date written.
        date_end (str | None): Latest date written.
        summary (str | None): One-paragraph summary.
        caption (str | None): What a photo shows.
        sensitive (int): 1 if kept out of answers by default.
        kind (str | None): Money kind, if the document has money.
        party (str | None): Who was paid, or who paid.
        amount (float | None): Grand total in dollars.
        category (str | None): Spending category.
        service (str | None): Vehicle service.
        odometer (int | None): Vehicle mileage.
        page_count (int): Pages in the document.
        first_page_id (str | None): First page with an image, for the thumbnail.
        tags (str | None): Comma-separated tags.
    """

    doc_id: str
    title: str | None
    doc_type: str | None
    date_start: str | None
    date_end: str | None
    summary: str | None
    caption: str | None
    sensitive: int
    kind: str | None
    party: str | None
    amount: float | None
    category: str | None
    service: str | None
    odometer: int | None
    page_count: int
    first_page_id: str | None
    tags: str | None


class DocumentList(BaseModel):
    """A page of the document list.

    Attributes:
        total (int): Documents matching the filters, across all pages.
        documents (list[DocumentRow]): This page of them.
    """

    total: int
    documents: list[DocumentRow]


class Page(BaseModel):
    """One page of a document, with its text.

    Attributes:
        page_id (str): ULID.
        page_no (int): 1-based position in the document.
        source_filename (str): Original file name.
        engine (str | None): What produced the text (e.g. Apple Vision, the PDF's text layer).
        confidence (float | None): OCR confidence, 0 to 1.
        text (str): The page's text.
        has_image (int): 0 for a text-only page (Word file, code, a long PDF's later pages).
    """

    page_id: str
    page_no: int
    source_filename: str
    engine: str | None
    confidence: float | None
    text: str
    has_image: int


class DocumentDetail(BaseModel):
    """One document in full.

    Attributes:
        doc_id (str): ULID.
        title (str | None): Title.
        doc_type (str | None): Type.
        date_start (str | None): Earliest date written.
        date_end (str | None): Latest date written.
        summary (str | None): Summary.
        caption (str | None): What a photo shows.
        sensitive (int): 1 if kept out of answers by default.
        created_at (str): When it was added (ISO timestamp).
        amount (Amount | None): Its money, if any.
        tags (list[str]): Tags, sorted.
        people (list[str]): People named.
        pages (list[Page]): Every page, in order.
    """

    doc_id: str
    title: str | None
    doc_type: str | None
    date_start: str | None
    date_end: str | None
    summary: str | None
    caption: str | None
    sensitive: int
    created_at: str
    amount: Amount | None
    tags: list[str]
    people: list[str]
    pages: list[Page]


class DocumentPatch(BaseModel):
    """Corrections to a document's extracted facts. Omitted fields are left alone.

    Attributes:
        title (str | None): New title.
        doc_type (DocType | None): New document type.
        date_start (str | None): New start date, YYYY-MM-DD.
        date_end (str | None): New end date, YYYY-MM-DD.
        summary (str | None): New summary.
        caption (str | None): New photo description.
        sensitive (bool | None): Whether to treat the document as sensitive.
        tags (list[str] | None): Replaces all tags.
        people (list[str] | None): Replaces all people.
    """

    title: str | None = None
    doc_type: DocType | None = None
    date_start: str | None = None
    date_end: str | None = None
    summary: str | None = None
    caption: str | None = None
    sensitive: bool | None = None
    tags: list[str] | None = None
    people: list[str] | None = None


class AmountPatch(BaseModel):
    """The money on a document. Sent whole: it replaces any existing row.

    Attributes:
        kind (AmountKind): Paid, quoted, or received.
        party (str | None): Who was paid, or who paid you.
        date (str | None): Date of the payment, quote, or award.
        amount (float | None): Grand total in dollars.
        odometer (int | None): Vehicle mileage.
        service (VehicleService | None): What vehicle work this was.
        category (SpendCategory | None): Spending category.
    """

    kind: AmountKind = "receipt"
    party: str | None = None
    date: str | None = None
    amount: float | None = None
    odometer: int | None = None
    service: VehicleService | None = None
    category: SpendCategory | None = None


class MergeRequest(BaseModel):
    """Documents to combine into one.

    Attributes:
        doc_ids (list[str]): Documents to merge, in page order; the first one is kept.
    """

    doc_ids: list[str] = Field(min_length=2)


class MergeResponse(BaseModel):
    """The document left after a merge.

    Attributes:
        doc_id (str): The surviving document.
        pages (int): Its page count.
    """

    doc_id: str
    pages: int


class StatusResponse(BaseModel):
    """A write that succeeded.

    Attributes:
        status (str): Always "ok".
    """

    status: Literal["ok"] = "ok"
