"""The ask graph's nodes, and the routing functions that pick the next node.

Nodes (each takes the state and the run's context, and returns only what it changes):
    route     classify the question: search the documents ("rag") or query the facts ("sql")
    sql       write and run one SELECT, fixing errors a few times; on failure, fall back to search
    plan      write a few different search wordings (on a retry: new ones, given what was found)
    retrieve  search every wording, keep each document's best page
    grade     mark each document match / related / unrelated, in one model call
    answer    name every match; with none, say so and name the related documents

Routing functions are plain rules, not model calls, so a small local model can't wander off.
"""

import json
import re
import sqlite3
from datetime import date
from typing import get_args

from langgraph.graph import END
from langgraph.runtime import Runtime

from attic.core import config, llm
from attic.core.exceptions import AskStateError
from attic.graphs.prompts.ask_prompts import (
    ANSWER_PROMPT,
    GRADE_PROMPT,
    NOT_FOUND,
    PLAN_PROMPT,
    ROUTE_PROMPT,
    SQL_ANSWER_PROMPT,
    SQL_PROMPT,
)
from attic.graphs.states.ask_state import AskContext, AskState, Candidate
from attic.graphs.utils import retrieval, sql_guard
from attic.pipeline.extract import DocType
from attic.schemas.ask import Answer
from attic.schemas.llm_outputs import Grade, Grades, Route, SearchPlan, SqlQuery
from attic.schemas.search import SearchHit, Source

Update = dict[str, object]
"""What a node returns: the state fields it changed."""

SQL_QUESTION = re.compile(
    r"\bhow (?:much|many)\b"
    r"|\bwhen\b.*\b(?:last|latest|most recent|first|earliest)\b"
    r"|\b(?:last|latest|most recent|first|earliest)\b.*\b(?:when|date)\b",
    re.IGNORECASE,
)
"""Wordings that always need SQL: counts, totals, and the latest or earliest date of something."""

SERVICE_FILTER = re.compile(r"\b((?:\w+\.)?)service\s*=\s*'([^']+)'", re.IGNORECASE)
"""An exact `service = '...'` filter, which misses invoices filed under another service."""

# --- start private functions ---


def _route_of(state: AskState) -> Route:
    """Return the routing decision, which every node after `route` relies on.

    Args:
        state (AskState): Current state.

    Returns:
        Route: The decision.

    Raises:
        AskStateError: If `route` hasn't run.
    """
    if state.route is None:
        raise AskStateError(detail="no route in state")
    return state.route


def _classify(question: str) -> Route:
    """Ask the model for a route and drop any suggested filter that isn't valid.

    Questions that plainly need a count, a sum, or the latest or earliest date go to SQL
    whatever the model says: search can't tell which of several matches is the newest.

    Args:
        question (str): The user's question.

    Returns:
        Route: Route with `doc_type` limited to known types and `year` to a plausible range.
    """
    route = llm.chat(ROUTE_PROMPT, question, Route)
    if SQL_QUESTION.search(question):
        route.route = "sql"
    # The model guesses a type far too eagerly, and a wrong filter hides the right
    # document completely, so keep one only when the question actually says that word.
    named = route.doc_type is not None and route.doc_type.split("_")[0] in question.lower()
    if route.doc_type not in get_args(DocType) or not named:
        route.doc_type = None
    if route.year is not None and not 1900 <= route.year <= date.today().year + 1:
        route.year = None
    if not route.search_query.strip():
        route.search_query = question
    return route


def _plan_queries(question: str, first: str, tried: list[str], found: list[Candidate]) -> list[str]:
    """Ask the model for search wordings that haven't been tried yet.

    On the first round `first` (the router's keywords) leads the list. On a retry the
    model sees what earlier rounds found, so it can look somewhere else.

    Args:
        question (str): The user's question.
        first (str): The router's search keywords.
        tried (list[str]): Wordings already searched.
        found (list[Candidate]): Documents already graded.

    Returns:
        list[str]: New wordings, at most `RAG_SEARCHES`; empty if the model only repeated itself.
    """
    user = f"Question: {question}"
    if tried:
        user += "\n\nAlready tried:\n" + "\n".join(f"- {q}" for q in tried)
    if found:
        seen = "\n".join(f"- {c.hit.title or 'Untitled'}: {c.verdict} ({c.reason})" for c in found)
        user += f"\n\nThose searches found these documents, none of them a match:\n{seen}"
    count = config.RAG_SEARCHES - (0 if tried else 1)
    plan = llm.chat(PLAN_PROMPT.format(count=count), user, SearchPlan)

    lead = [] if tried else [first]
    used = {q.lower() for q in tried}
    out: list[str] = []
    for query in [*lead, *plan.queries]:
        query = " ".join(query.split())
        if query and query.lower() not in used:
            used.add(query.lower())
            out.append(query)
    return out[: config.RAG_SEARCHES]


def _widen_service(query: str) -> str:
    """Make each `service = 'x'` filter also match 'x' in the title or summary.

    A document holds one service, so an invoice for an oil change plus repairs is filed as
    'repair'. The model often ignores the prompt rule to look in the title and summary too.

    Args:
        query (str): SQL written by the model.

    Returns:
        str: The query with every exact service filter widened.
    """

    def widen(m: re.Match[str]) -> str:
        table, name = m.group(1), m.group(2)
        like = f"'%{name}%'"
        return f"({m.group(0)} OR {table}title LIKE {like} OR {table}summary LIKE {like})"

    return SERVICE_FILTER.sub(widen, query)


def _grade(conn: sqlite3.Connection, question: str, hits: list[SearchHit]) -> dict[int, Grade]:
    """Grade a few documents in one model call.

    Args:
        conn (sqlite3.Connection): Open archive database.
        question (str): The user's question.
        hits (list[SearchHit]): The documents, each by its best page.

    Returns:
        dict[int, Grade]: Grades by position in `hits`, from 0. A document the model
            skipped has no entry.
    """
    blocks = []
    for n, hit in enumerate(hits, start=1):
        row = conn.execute("SELECT summary FROM documents WHERE doc_id = ?", (hit.doc_id,)).fetchone()
        summary = f"Summary: {row[0]}\n" if row and row[0] else ""
        text = retrieval.page_text(conn, hit.page_id, config.RAG_GRADE_CHARS)
        blocks.append(f"[{n}] {retrieval.label(hit)}\n{summary}Text: {text}")
    user = f"Question: {question}\n\nDocuments:\n\n" + "\n\n".join(blocks)
    grades = llm.chat(GRADE_PROMPT, user, Grades).grades
    return {g.n - 1: g for g in grades if 1 <= g.n <= len(hits)}


# --- end private functions ---


# --- nodes ---


def route_node(state: AskState, runtime: Runtime[AskContext]) -> Update:
    """Classify the question.

    Args:
        state (AskState): Needs `question`.
        runtime (Runtime[AskContext]): Unused.

    Returns:
        Update: `route`.
    """
    return {"route": _classify(state.question)}


def sql_node(state: AskState, runtime: Runtime[AskContext]) -> Update:
    """Write and run SQL, sending errors back to the model up to `SQL_RETRIES` times.

    Args:
        state (AskState): Needs `question`.
        runtime (Runtime[AskContext]): The archive.

    Rows with a `doc_id` become the answer's sources, so the documents they name can be opened.

    Returns:
        Update: `answer` on success; otherwise `note`, and the graph falls back to search.
    """
    system = SQL_PROMPT.format(today=date.today().isoformat())
    user = f"Question: {state.question}"
    query = error = ""
    for _ in range(config.SQL_RETRIES + 1):
        if error:
            user = f"{user}\n\nYour previous query:\n{query}\nfailed with: {error}\nWrite a corrected query."
        query = _widen_service(llm.chat(system, user, SqlQuery).sql)
        try:
            query = sql_guard.check_sql(query)
            rows = sql_guard.run_sql(runtime.context.paths.db, query)
            break
        except (ValueError, sqlite3.Error) as e:
            error = str(e)
    else:
        return {"note": f"SQL didn't work, so this answer comes from search instead ({error})"}

    # Rows that name a document become numbered sources the answer can cite and link to.
    doc_ids = [str(row["doc_id"]) for row in rows if row.get("doc_id")]
    hits = retrieval.document_hits(runtime.context.conn, doc_ids)[: config.SQL_SOURCES]
    number = {hit.doc_id: n for n, hit in enumerate(hits, start=1)}
    lines = []
    for row in rows:
        n = number.get(str(row.get("doc_id")))
        shown = {k: v for k, v in row.items() if k != "doc_id"}
        lines.append(f"[{n}] {json.dumps(shown, default=str)}" if n else json.dumps(shown, default=str))
    result = "\n".join(lines)
    text = llm.chat_text(
        SQL_ANSWER_PROMPT, f"Question: {state.question}\n\nQuery:\n{query}\n\nRows:\n{result}"
    )
    sources = [Source(**hit.model_dump(), verdict="match") for hit in hits]
    answer = Answer(question=state.question, route="sql", text=text, sql=query, rows=rows, sources=sources)
    return {"answer": answer}


def plan_node(state: AskState, runtime: Runtime[AskContext]) -> Update:
    """Plan this round's search wordings.

    Args:
        state (AskState): Needs `question` and `route`; uses `tried` and `graded` on a retry.
        runtime (Runtime[AskContext]): Unused.

    Returns:
        Update: `queries`, the grown `tried`, and `rounds` plus one.
    """
    queries = _plan_queries(state.question, _route_of(state).search_query, state.tried, state.graded)
    return {"queries": queries, "tried": state.tried + queries, "rounds": state.rounds + 1}


def retrieve_node(state: AskState, runtime: Runtime[AskContext]) -> Update:
    """Search this round's wordings, skipping documents graded in an earlier round.

    Args:
        state (AskState): Needs `queries` and `route`; uses `graded`.
        runtime (Runtime[AskContext]): The archive.

    Returns:
        Update: `hits`, one page per document.
    """
    route = _route_of(state)
    seen = {c.hit.doc_id for c in state.graded}
    hits = retrieval.merge_searches(runtime.context.conn, state.queries, route.doc_type, route.year, seen)
    return {"hits": hits}


def grade_node(state: AskState, runtime: Runtime[AskContext]) -> Update:
    """Mark each of this round's documents as a match, related, or unrelated.

    Documents are graded `RAG_GRADE_BATCH` at a time, because a 7B model shown many at
    once skips some. Skipped documents are asked about once more; one still skipped
    counts as unrelated, so it is never shown without a reason.

    Args:
        state (AskState): Needs `question` and `hits`; uses `graded`.
        runtime (Runtime[AskContext]): The archive.

    Returns:
        Update: `graded`, with this round's documents added.
    """
    conn, hits = runtime.context.conn, state.hits
    grades: dict[int, Grade] = {}
    for start in range(0, len(hits), config.RAG_GRADE_BATCH):
        batch = _grade(conn, state.question, hits[start : start + config.RAG_GRADE_BATCH])
        grades |= {start + i: g for i, g in batch.items()}
    missing = [i for i in range(len(hits)) if i not in grades]
    if missing:
        retry = _grade(conn, state.question, [hits[i] for i in missing])
        grades |= {missing[i]: g for i, g in retry.items()}

    new = []
    for i, hit in enumerate(hits):
        g = grades.get(i)
        verdict, reason = (g.verdict, g.reason) if g else ("unrelated", "not graded")
        new.append(Candidate(hit=hit, verdict=verdict, reason=reason))
    return {"graded": state.graded + new}


def answer_node(state: AskState, runtime: Runtime[AskContext]) -> Update:
    """Write the answer from the matches, then name the related documents.

    Matches are cited first, then related documents, up to `ASK_SOURCES` in all. With
    no match, the answer says so and describes the related documents instead.
    Unrelated documents are never cited. If nothing is even related, the answer is
    `NOT_FOUND` and the model isn't called.

    Args:
        state (AskState): Needs `question`; uses `graded` and `note`.
        runtime (Runtime[AskContext]): The archive.

    Returns:
        Update: `answer`, with sources in [n] order.
    """
    matches = [c for c in state.graded if c.verdict == "match"]
    related = [c for c in state.graded if c.verdict == "related"]
    cited = (matches + related)[: config.ASK_SOURCES]
    text = NOT_FOUND
    if cited:
        blocks = []
        for n, c in enumerate(cited, start=1):
            body = retrieval.page_text(runtime.context.conn, c.hit.page_id, config.ASK_SOURCE_MAX_CHARS)
            blocks.append(f"[{n}] {c.verdict.upper()}: {retrieval.label(c.hit)}\n{body}")
        user = f"Question: {state.question}\n\nSources:\n\n" + "\n\n".join(blocks)
        # The labels are for the model; remove them if it repeats one.
        text = re.sub(r"\b(?:MATCH|RELATED)\b:?\s*", "", llm.chat_text(ANSWER_PROMPT, user)).strip()
    sources = [
        Source(**c.hit.model_dump(), verdict="match" if c.verdict == "match" else "related") for c in cited
    ]
    return {
        "answer": Answer(question=state.question, route="rag", text=text, note=state.note, sources=sources)
    }


# --- routing functions ---


def choose_after_route(state: AskState) -> str:
    """Send a "how much / how many / list" question to SQL, everything else to search.

    Args:
        state (AskState): Needs `route`.

    Returns:
        str: "sql" or "plan".
    """
    return "sql" if _route_of(state).route == "sql" else "plan"


def choose_after_sql(state: AskState) -> str:
    """Finish if SQL produced an answer; otherwise fall back to search.

    Args:
        state (AskState): Uses `answer`.

    Returns:
        str: END or "plan".
    """
    return END if state.answer is not None else "plan"


def choose_after_grade(state: AskState) -> str:
    """Search again once when this round found documents but none was a match.

    An empty round means the archive has nothing more to give, and with no new
    wordings another round would only repeat the last one.

    Args:
        state (AskState): Needs `hits`, `queries`, `rounds`; uses `graded`.

    Returns:
        str: "plan" to search again, or "answer".
    """
    found_match = any(c.verdict == "match" for c in state.graded)
    retries_left = state.rounds <= config.RAG_RETRIES
    if state.hits and state.queries and retries_left and not found_match:
        return "plan"
    return "answer"
