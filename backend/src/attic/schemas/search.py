"""Search results: a matching page, and the same page as a cited source in an answer."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class SearchHit(BaseModel):
    """One matching page.

    Attributes:
        doc_id (str): Document the page belongs to.
        page_id (str): The matching page.
        page_no (int): 1-based page number within the document.
        title (str | None): Document title, if extracted.
        doc_type (str | None): Document type, if extracted.
        date_start (str | None): Earliest date the document was written.
        date_end (str | None): Latest date the document was written.
        source_filename (str): Original name of the raw file.
        image_path (str | None): Page image, relative to `archive/`; None for a text-native file.
        snippet (str): Short excerpt of the page text around the first matching word.
        score (float): Combined RRF score; higher is better.
        matched_by (str): "keyword", "meaning", or "both".
    """

    model_config = ConfigDict(frozen=True)

    doc_id: str
    page_id: str
    page_no: int
    title: str | None
    doc_type: str | None
    date_start: str | None
    date_end: str | None
    source_filename: str
    image_path: str | None
    snippet: str
    score: float
    matched_by: str


class Source(SearchHit):
    """A page an answer cites, with how well it answers the question.

    Attributes:
        verdict (str | None): "match" (what was asked for) or "related" (same subject, not what
            was asked); None on answers saved before grading existed.
    """

    verdict: Literal["match", "related"] | None = None


class SearchResponse(BaseModel):
    """The result of `GET /api/search`.

    Attributes:
        hits (list[SearchHit]): Matching pages, best first.
    """

    hits: list[SearchHit]
