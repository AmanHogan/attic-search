"""Application service for asking a question: runs the ask graph, checks its state, logs the result.

Contains no answering logic of its own; that lives in the graph's nodes.
"""

import json
import sqlite3
from collections.abc import Iterator

from langchain_core.messages import BaseMessage
from pydantic import ValidationError

from attic.core import llm
from attic.core.config import Paths
from attic.core.exceptions import AppException, AskStateError, ModelUnavailableError
from attic.core.logging import logger
from attic.graphs.ask_graph import ask_graph
from attic.graphs.states.ask_state import AskContext, AskState, Candidate
from attic.repositories.route_log_repository import insert_route_log
from attic.schemas.ask import Answer
from attic.schemas.llm_outputs import Route
from attic.schemas.stream import StepEvent, TokenEvent

# --- start private functions ---


def _label(node: str, update: dict[str, object]) -> str | None:
    """Describe a node's update in a few words for the user, or None to say nothing.

    Args:
        node (str): The node that finished.
        update (dict[str, object]): What it returned.

    Returns:
        str | None: E.g. "Checked 15 documents: 2 match, 3 related".
    """
    match node, update:
        case "route", {"route": Route(route="sql")}:
            return "Looking this up in the database"
        case "route", _:
            return "Searching your documents"
        case "sql", {"answer": Answer(rows=rows)}:
            return f"Database query found {len(rows)} row{'' if len(rows) == 1 else 's'}"
        case "sql", _:
            return "Database query didn't work; searching instead"
        case "plan", {"queries": list() as queries} if queries:
            return "Searching for: " + ", ".join(str(q) for q in queries)
        case "retrieve", {"hits": list() as hits}:
            return f"Found {len(hits)} document{'' if len(hits) == 1 else 's'}"
        case "grade", {"graded": list() as graded}:
            verdicts = [c.verdict for c in graded if isinstance(c, Candidate)]
            return (
                f"Checked {len(verdicts)} documents: {verdicts.count('match')} match, "
                f"{verdicts.count('related')} related"
            )
    return None


# --- end private functions ---


def ask_stream(
    conn: sqlite3.Connection, paths: Paths, question: str
) -> Iterator[StepEvent | TokenEvent | Answer]:
    """Answer a question, reporting each step and the answer's words as they come.

    Args:
        conn (sqlite3.Connection): Open archive database.
        paths (Paths): Archive locations.
        question (str): The user's question.

    Yields:
        StepEvent | TokenEvent | Answer: Steps and answer text while it runs; the finished
            `Answer` last.

    Raises:
        ModelUnavailableError: If the local model couldn't be reached or failed.
        AskStateError: If the graph finished without an answer.
    """
    logger.info("Ask: %s", question)
    final: object = None
    try:
        for mode, chunk in ask_graph.stream(
            AskState(question=question),
            context=AskContext(conn, paths),
            stream_mode=["updates", "messages", "values"],
        ):
            if mode == "messages" and isinstance(chunk, tuple):
                message, metadata = chunk
                tagged = isinstance(metadata, dict) and llm.TEXT_TAG in metadata.get("tags", [])
                if tagged and isinstance(message, BaseMessage) and message.text:
                    yield TokenEvent(text=message.text)
            elif mode == "updates" and isinstance(chunk, dict):
                for node, update in chunk.items():
                    if label := _label(str(node), update if isinstance(update, dict) else {}):
                        yield StepEvent(node=str(node), label=label)
            elif mode == "values":
                final = chunk
    except AppException:
        raise
    except Exception as exc:
        raise ModelUnavailableError(detail=str(exc)) from exc

    try:
        state = AskState.model_validate(final)
    except ValidationError as exc:
        raise AskStateError(detail=str(exc)) from exc
    if state.answer is None or state.route is None:
        raise AskStateError(detail="the graph finished without an answer")

    route = state.route
    filters = json.dumps({"doc_type": route.doc_type, "year": route.year, "search_query": route.search_query})
    insert_route_log(conn, question, state.answer.route, filters, state.answer.sql, state.answer.text)
    logger.info("Answered via %s with %d source(s)", state.answer.route, len(state.answer.sources))
    yield state.answer


def ask(conn: sqlite3.Connection, paths: Paths, question: str) -> Answer:
    """Answer a natural-language question from the archive, and log it.

    Args:
        conn (sqlite3.Connection): Open archive database.
        paths (Paths): Archive locations.
        question (str): The user's question.

    Returns:
        Answer: The answer, with its sources and, for SQL, the query and rows.

    Raises:
        ModelUnavailableError: If the local model couldn't be reached or failed.
        AskStateError: If the graph finished without an answer.
    """
    answer = None
    for event in ask_stream(conn, paths, question):
        if isinstance(event, Answer):
            answer = event
    if answer is None:
        raise AskStateError(detail="the graph finished without an answer")
    return answer
