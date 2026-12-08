"""Archive counts for the sidebar and dashboard."""

from pydantic import BaseModel


class JobCount(BaseModel):
    """Jobs at one pipeline stage and status.

    Attributes:
        stage (str): e.g. "ocr", "extract", "index".
        status (str): e.g. "pending", "done", "error".
        n (int): How many.
    """

    stage: str
    status: str
    n: int


class TypeCount(BaseModel):
    """Documents of one type.

    Attributes:
        doc_type (str): The type, or "unextracted".
        n (int): How many.
    """

    doc_type: str
    n: int


class YearCount(BaseModel):
    """Documents dated in one year.

    Attributes:
        year (str): Four-digit year.
        n (int): How many.
    """

    year: str
    n: int


class Stats(BaseModel):
    """Archive counts.

    Attributes:
        documents (int): Documents.
        pages (int): Pages.
        raw_files (int): Original files.
        jobs (list[JobCount]): Pipeline work by stage and status.
        doc_types (list[TypeCount]): Documents by type, most common first.
        years (list[YearCount]): Documents by year, newest first.
    """

    documents: int
    pages: int
    raw_files: int
    jobs: list[JobCount]
    doc_types: list[TypeCount]
    years: list[YearCount]
