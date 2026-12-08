"""Asking a question: the request and the answer."""

from typing import Literal

from pydantic import BaseModel, Field

from attic.schemas.search import Source

SqlValue = str | int | float | None
"""One cell of a SQL result row."""


class AskRequest(BaseModel):
    """A question for the archive.

    Attributes:
        question (str): The question, in plain English.
    """

    question: str = Field(min_length=1)


class Answer(BaseModel):
    """The result of asking one question.

    Attributes:
        question (str): What was asked.
        route (str): Path that produced the answer: "rag" (search) or "sql".
        text (str): The answer.
        note (str | None): Anything worth telling the user, e.g. that SQL fell back to search.
        sql (str | None): The query that ran (SQL route).
        rows (list[dict[str, SqlValue]]): The query's result rows (SQL route).
        sources (list[Source]): Pages the answer is based on (search route), numbered from 1.
    """

    question: str
    route: Literal["rag", "sql"]
    text: str
    note: str | None = None
    sql: str | None = None
    rows: list[dict[str, SqlValue]] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
