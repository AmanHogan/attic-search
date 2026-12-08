"""Structured outputs: each model is sent to Ollama as a JSON schema, so the reply always parses."""

from typing import Literal

from pydantic import BaseModel

Verdict = Literal["match", "related", "unrelated"]
"""How well a document answers the question."""


class Route(BaseModel):
    """The model's routing decision for a question.

    Attributes:
        route (str): "rag" (search the documents) or "sql" (query the facts tables).
        doc_type (str | None): Suggested document-type filter.
        year (int | None): Suggested year filter.
        search_query (str): Question rewritten as search keywords.
    """

    route: Literal["rag", "sql"]
    doc_type: str | None
    year: int | None
    search_query: str


class SqlQuery(BaseModel):
    """The model's generated SQL.

    Attributes:
        sql (str): One SELECT statement.
    """

    sql: str


class SearchPlan(BaseModel):
    """The model's search wordings for a question.

    Attributes:
        queries (list[str]): Short search queries, best first.
    """

    queries: list[str]


class Grade(BaseModel):
    """The model's verdict on one numbered document.

    Attributes:
        n (int): The document's number in the grading prompt, from 1.
        verdict (Verdict): match, related, or unrelated.
        reason (str): Why, in a few words.
    """

    n: int
    verdict: Verdict
    reason: str


class Grades(BaseModel):
    """The model's verdicts on every document it was shown.

    Attributes:
        grades (list[Grade]): One verdict per document.
    """

    grades: list[Grade]
