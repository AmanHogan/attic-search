"""The ask graph's state (what flows between nodes) and context (what every node can use)."""

import sqlite3
from dataclasses import dataclass

from pydantic import BaseModel, Field

from attic.core.config import Paths
from attic.schemas.ask import Answer
from attic.schemas.llm_outputs import Route, Verdict
from attic.schemas.search import SearchHit


@dataclass(frozen=True)
class AskContext:
    """Fixed for one run: passed to `invoke(..., context=...)` and read by nodes as `runtime.context`.

    Attributes:
        conn (sqlite3.Connection): Open archive database.
        paths (Paths): Archive locations.
    """

    conn: sqlite3.Connection
    paths: Paths


class Candidate(BaseModel):
    """A retrieved document (its best page) and the grader's verdict on it.

    Attributes:
        hit (SearchHit): The document's best-matching page.
        verdict (Verdict): match, related, or unrelated.
        reason (str): The grader's reason.
    """

    hit: SearchHit
    verdict: Verdict
    reason: str


class AskState(BaseModel):
    """What the graph carries from node to node. Each node returns only the fields it changes.

    Attributes:
        question (str): The user's question (the only input).
        route (Route | None): The routing decision; set by `route`.
        note (str | None): Something to tell the user, e.g. that SQL fell back to search.
        tried (list[str]): Every search wording used so far.
        queries (list[str]): The wordings planned for this round.
        rounds (int): Search rounds started.
        hits (list[SearchHit]): This round's documents (best page each), not yet graded.
        graded (list[Candidate]): Every graded document, in the order found.
        answer (Answer | None): The final answer (the only output); set by `sql` or `answer`.
    """

    question: str
    route: Route | None = None
    note: str | None = None
    tried: list[str] = Field(default_factory=list)
    queries: list[str] = Field(default_factory=list)
    rounds: int = 0
    hits: list[SearchHit] = Field(default_factory=list)
    graded: list[Candidate] = Field(default_factory=list)
    answer: Answer | None = None
