import re
import sqlite3
from collections.abc import Callable

import pytest
from pydantic import BaseModel

from attic.core import config, llm
from attic.core.config import Paths
from attic.graphs.ask_graph import ask_graph
from attic.graphs.nodes import ask_nodes
from attic.graphs.prompts.ask_prompts import NOT_FOUND
from attic.graphs.utils import retrieval, sql_guard
from attic.pipeline.extract import AmountFacts, DocFacts
from attic.schemas.llm_outputs import Grade, Grades, Route, SearchPlan, SqlQuery, Verdict
from attic.schemas.search import SearchHit
from attic.services.ask_service import ask


def receipt(title: str, vendor: str, when: str, total: float) -> DocFacts:
    return DocFacts(
        doc_type="receipt",
        title=title,
        date_start=when,
        date_end=when,
        people=[],
        tags=["car"],
        summary="",
        sensitive=False,
        amount=AmountFacts(party=vendor, date=when, total=total, odometer=None, service=None, category="car"),
    )


DOCS = [
    (
        "oil1.pdf",
        "JIFFY LUBE oil change synthetic total 45.99",
        receipt("Oil change", "Jiffy Lube", "2024-03-05", 45.99),
    ),
    (
        "oil2.pdf",
        "JIFFY LUBE oil change conventional total 30.00",
        receipt("Oil change", "Jiffy Lube", "2024-09-10", 30.0),
    ),
    (
        "letter.pdf",
        "Dear grandma, thank you for the birthday card",
        DocFacts(
            doc_type="letter",
            title="Thank-you letter",
            date_start="2019-06-01",
            date_end="2019-06-01",
            people=["Grandma"],
            tags=["family"],
            summary="",
            sensitive=False,
            amount=None,
        ),
    ),
]
"""Two receipts and a letter, run through the full pipeline."""


class FakeModel:
    """Scripted stand-in for the LLM that records what it was asked.

    Attributes:
        route (Route): Returned for every routing call.
        sql (list[str]): Returned, in order, for each SQL-writing call.
        reply (str): Returned for every free-text call.
        plans (list[list[str]]): Search wordings returned, in order, for each planning call;
            once used up, planning returns no new wordings.
        grades (dict[str, Verdict]): Verdict by document title; any other title is unrelated.
        prompts (list[str]): Every user message received, in order.
        text_calls (int): Number of free-text calls.
        plan_calls (int): Number of planning calls.
    """

    def __init__(
        self,
        route: Route,
        sql: list[str] | None = None,
        reply: str = "the answer",
        plans: list[list[str]] | None = None,
        grades: dict[str, Verdict] | None = None,
    ) -> None:
        self.route = route
        self.sql = list(sql or [])
        self.reply = reply
        self.plans = list(plans or [])
        self.grades = grades or {}
        self.prompts: list[str] = []
        self.text_calls = 0
        self.plan_calls = 0

    def chat(self, system: str, user: str, schema: type[BaseModel]) -> BaseModel:
        self.prompts.append(user)
        if schema is Route:
            return self.route
        if schema is SearchPlan:
            self.plan_calls += 1
            return SearchPlan(queries=self.plans.pop(0) if self.plans else [])
        if schema is Grades:
            # Each document block starts "[n] Title (type, date), page p".
            found = re.findall(r"^\[(\d+)\] (.+?) \(", user, flags=re.MULTILINE)
            return Grades(
                grades=[
                    Grade(n=int(n), verdict=self.grades.get(title, "unrelated"), reason="")
                    for n, title in found
                ]
            )
        return SqlQuery(sql=self.sql.pop(0))

    def chat_text(self, system: str, user: str, model: str = config.ASK_MODEL) -> str:
        self.prompts.append(user)
        self.text_calls += 1
        return self.reply


@pytest.fixture
def archive(build_archive: Callable[..., None]) -> None:
    """The DOCS, ingested, OCR'd, extracted, and indexed.

    Args:
        build_archive (Callable[..., None]): Runs documents through the pipeline.
    """
    build_archive(DOCS)


def use_model(monkeypatch: pytest.MonkeyPatch, model: FakeModel) -> FakeModel:
    """Route all calls to the question-answering model to a scripted fake.

    Args:
        monkeypatch (pytest.MonkeyPatch): Pytest's patching helper.
        model (FakeModel): The fake to use.

    Returns:
        FakeModel: The same fake, for inspecting afterwards.
    """
    monkeypatch.setattr(llm, "chat", model.chat)
    monkeypatch.setattr(llm, "chat_text", model.chat_text)
    return model


def rag(query: str, doc_type: str | None = None, year: int | None = None) -> Route:
    return Route(route="rag", doc_type=doc_type, year=year, search_query=query)


SQL_ROUTE = Route(route="sql", doc_type=None, year=None, search_query="oil change spending")
"""A routing decision that sends the question down the SQL path."""


@pytest.mark.usefixtures("archive")
def test_rag_answers_from_numbered_sources(
    paths: Paths, conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """RAG sends the top pages to the model as numbered sources and returns them with the answer.

    Args:
        paths (Paths): Temporary archive locations.
        conn (sqlite3.Connection): Initialized test database.
        monkeypatch (pytest.MonkeyPatch): Replaces the LLM.
    """
    model = use_model(
        monkeypatch,
        FakeModel(
            rag("grandma birthday"), reply="She thanked grandma [1].", grades={"Thank-you letter": "match"}
        ),
    )

    answer = ask(conn, paths, "what did I write to grandma?")

    assert answer.route == "rag" and answer.text == "She thanked grandma [1]."
    assert [h.title for h in answer.sources] == ["Thank-you letter"]
    assert [h.verdict for h in answer.sources] == ["match"]
    assert "[1] MATCH: Thank-you letter" in model.prompts[-1]
    assert "Dear grandma" in model.prompts[-1]


def test_rag_with_empty_archive_skips_model(
    paths: Paths, conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With nothing to search, RAG says so without calling the model.

    (Meaning search ranks every page, so in a non-empty archive there are always
    sources; the model is then instructed to say when they don't hold the answer.)

    Args:
        paths (Paths): Temporary archive locations.
        conn (sqlite3.Connection): Initialized, empty test database.
        monkeypatch (pytest.MonkeyPatch): Replaces the LLM.
    """
    model = use_model(monkeypatch, FakeModel(rag("zz", doc_type="photo")))

    answer = ask(conn, paths, "zz")

    assert answer.text == "I couldn't find that in your documents."
    assert model.text_calls == 0


@pytest.mark.usefixtures("archive")
def test_rag_drops_filters_when_nothing_matches(
    paths: Paths, conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_model(monkeypatch, FakeModel(rag("grandma", year=1990), grades={"Thank-you letter": "match"}))

    answer = ask(conn, paths, "letter to grandma in 1990")

    assert answer.sources[0].title == "Thank-you letter"


def test_invalid_route_filters_are_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    use_model(monkeypatch, FakeModel(Route(route="rag", doc_type="banana", year=3000, search_query="  ")))

    route = ask_nodes._classify("anything")

    assert (route.doc_type, route.year, route.search_query) == (None, None, "anything")


@pytest.mark.usefixtures("archive")
def test_sql_answers_and_logs(
    paths: Paths, conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The SQL route runs the model's query over the views and logs the question.

    Args:
        paths (Paths): Temporary archive locations.
        conn (sqlite3.Connection): Initialized test database.
        monkeypatch (pytest.MonkeyPatch): Replaces the LLM.
    """
    query = "SELECT round(sum(amount), 2) AS total FROM amounts_v WHERE party LIKE '%jiffy%'"
    model = use_model(monkeypatch, FakeModel(SQL_ROUTE, sql=[query], reply="You spent $75.99."))

    answer = ask(conn, paths, "how much did I spend at Jiffy Lube?")

    assert answer.route == "sql" and answer.text == "You spent $75.99."
    assert answer.rows == [{"total": 75.99}]
    assert '"total": 75.99' in model.prompts[-1]
    log = conn.execute("SELECT route, sql, answer FROM route_log").fetchone()
    assert tuple(log) == ("sql", query, "You spent $75.99.")


@pytest.mark.usefixtures("archive")
def test_sql_error_is_sent_back_for_a_fix(
    paths: Paths, conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    good = "SELECT count(*) AS n FROM amounts_v"
    model = use_model(monkeypatch, FakeModel(SQL_ROUTE, sql=["SELECT nope FROM amounts_v", good]))

    answer = ask(conn, paths, "how many receipts?")

    assert answer.sql == good and answer.rows == [{"n": 2}]
    assert "failed with: no such column: nope" in model.prompts[2]


@pytest.mark.usefixtures("archive")
def test_sql_falls_back_to_rag(
    paths: Paths, conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_model(
        monkeypatch, FakeModel(SQL_ROUTE, sql=["DELETE FROM documents"] * 3, grades={"Oil change": "match"})
    )

    answer = ask(conn, paths, "how much on oil changes?")

    assert answer.route == "rag"
    assert answer.note is not None and "SQL didn't work" in answer.note
    assert answer.sources[0].title == "Oil change"


@pytest.mark.usefixtures("archive")
def test_no_match_answers_from_related_documents(
    paths: Paths, conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no match, the answer still names related documents, and unrelated ones are left out.

    Args:
        paths (Paths): Temporary archive locations.
        conn (sqlite3.Connection): Initialized test database.
        monkeypatch (pytest.MonkeyPatch): Replaces the LLM.
    """
    model = use_model(monkeypatch, FakeModel(rag("grandma"), grades={"Thank-you letter": "related"}))

    answer = ask(conn, paths, "did grandma send me a birthday card?")

    assert [h.title for h in answer.sources] == ["Thank-you letter"]
    assert [h.verdict for h in answer.sources] == ["related"]
    assert "[1] RELATED: Thank-you letter" in model.prompts[-1]
    assert "Oil change" not in model.prompts[-1]
    assert model.plan_calls == 2  # no match, so it searched once more before answering


@pytest.mark.usefixtures("archive")
def test_matches_are_cited_before_related_documents(
    paths: Paths, conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    grades: dict[str, Verdict] = {"Thank-you letter": "match", "Oil change": "related"}
    model = use_model(monkeypatch, FakeModel(rag("grandma"), reply="MATCH: The letter [1].", grades=grades))

    answer = ask(conn, paths, "what did I write to grandma?")

    assert [(h.title, h.verdict) for h in answer.sources] == [
        ("Thank-you letter", "match"),
        ("Oil change", "related"),
        ("Oil change", "related"),
    ]
    assert "[1] MATCH: Thank-you letter" in model.prompts[-1]
    assert "[2] RELATED: Oil change" in model.prompts[-1]
    assert answer.text == "The letter [1]."  # a label the model echoes is removed


@pytest.mark.usefixtures("archive")
def test_grading_runs_in_batches_and_skipped_documents_are_unrelated(
    paths: Paths, conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each grading call sees at most `RAG_GRADE_BATCH` documents; one the model skips twice is dropped.

    Args:
        paths (Paths): Temporary archive locations.
        conn (sqlite3.Connection): Initialized test database.
        monkeypatch (pytest.MonkeyPatch): Replaces the LLM.
    """
    monkeypatch.setattr(config, "RAG_GRADE_BATCH", 2)
    model = FakeModel(rag("grandma"), grades={"Thank-you letter": "related", "Oil change": "related"})
    seen: list[int] = []
    plain_chat = model.chat

    def skipping_chat(system: str, user: str, schema: type[BaseModel]) -> BaseModel:
        result = plain_chat(system, user, schema)
        if isinstance(result, Grades):
            seen.append(len(result.grades))
            # Never grade the letter.
            keep = [g for g in result.grades if f"[{g.n}] Thank-you letter" not in user]
            return Grades(grades=keep)
        return result

    monkeypatch.setattr(llm, "chat", skipping_chat)
    monkeypatch.setattr(llm, "chat_text", model.chat_text)

    answer = ask(conn, paths, "did grandma send me a birthday card?")

    assert max(seen) <= 2
    assert "Thank-you letter" not in [h.title for h in answer.sources]
    assert {h.title for h in answer.sources} == {"Oil change"}


@pytest.mark.usefixtures("archive")
def test_retry_finds_a_match_with_new_wording(
    paths: Paths, conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A round with no match plans new wordings, skips documents already graded, and can find one.

    Args:
        paths (Paths): Temporary archive locations.
        conn (sqlite3.Connection): Initialized test database.
        monkeypatch (pytest.MonkeyPatch): Replaces the LLM and keeps one document per round.
    """
    monkeypatch.setattr(config, "RAG_DOCS", 1)
    model = use_model(
        monkeypatch,
        FakeModel(
            rag("jiffy lube oil"), plans=[[], ["grandma birthday card"]], grades={"Thank-you letter": "match"}
        ),
    )

    answer = ask(conn, paths, "what did I thank grandma for?")

    assert [h.title for h in answer.sources] == ["Thank-you letter"]
    assert "Already tried:\n- jiffy lube oil" in model.prompts[3]
    assert "Oil change: unrelated" in model.prompts[3]


@pytest.mark.usefixtures("archive")
def test_nothing_related_skips_the_answer_model(
    paths: Paths, conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = use_model(monkeypatch, FakeModel(rag("zebra")))

    answer = ask(conn, paths, "where is my zebra?")

    assert answer.text == NOT_FOUND and answer.sources == []
    assert model.text_calls == 0


def test_plan_puts_router_words_first_and_drops_repeats(monkeypatch: pytest.MonkeyPatch) -> None:
    use_model(
        monkeypatch, FakeModel(rag("x"), plans=[["Theory of Computation", " automata ", "", "automata"]])
    )

    queries = ask_nodes._plan_queries("q", "theory of computation", [], [])

    assert queries == ["theory of computation", "automata"]


def hit(doc_id: str, page_id: str) -> SearchHit:
    return SearchHit(
        doc_id=doc_id,
        page_id=page_id,
        page_no=1,
        title=doc_id,
        doc_type="note",
        date_start=None,
        date_end=None,
        source_filename="f.pdf",
        image_path=None,
        snippet="",
        score=0.0,
        matched_by="keyword",
    )


def test_retrieve_merges_document_rankings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Documents found by several wordings rank first, keep their best page, and graded ones are skipped.

    Args:
        monkeypatch (pytest.MonkeyPatch): Replaces document search with fixed rankings.
    """
    results = {
        "first": [hit("book", "b1"), hit("notes", "n1"), hit("seen", "s1")],
        "second": [hit("notes", "n2"), hit("exam", "e1")],
    }
    monkeypatch.setattr(retrieval, "search_documents", lambda conn, query, *args, **kwargs: results[query])

    hits = retrieval.merge_searches(None, ["first", "second"], None, None, exclude={"seen"})  # type: ignore[arg-type]

    assert [(h.doc_id, h.page_id) for h in hits] == [("notes", "n2"), ("book", "b1"), ("exam", "e1")]


@pytest.mark.parametrize(
    "sql",
    ["DELETE FROM documents", "SELECT 1; DROP TABLE jobs", "PRAGMA table_info(jobs)", "ATTACH 'x.db' AS x"],
)
def test_check_sql_rejects(sql: str) -> None:
    with pytest.raises(ValueError):
        sql_guard.check_sql(sql)


def test_check_sql_accepts_fenced_select() -> None:
    assert sql_guard.check_sql("```sql\nSELECT 1;\n```") == "SELECT 1"


@pytest.mark.usefixtures("archive")
@pytest.mark.parametrize("sql", ["SELECT * FROM jobs", "SELECT * FROM documents", "SELECT * FROM amounts"])
def test_run_sql_blocks_tables_outside_views(paths: Paths, sql: str) -> None:
    with pytest.raises(sqlite3.DatabaseError, match="prohibited"):
        sql_guard.run_sql(paths.db, sql)


@pytest.mark.usefixtures("archive")
def test_run_sql_reads_views(paths: Paths) -> None:
    rows = sql_guard.run_sql(
        paths.db, "SELECT doc_type, count(*) AS n FROM documents_v GROUP BY 1 ORDER BY 1"
    )

    assert rows == [{"doc_type": "letter", "n": 1}, {"doc_type": "receipt", "n": 2}]


def test_graph_wiring() -> None:
    """The compiled graph has the six nodes and the edges `ask_graph`'s docstring describes."""
    g = ask_graph.get_graph()
    assert set(g.nodes) == {"__start__", "route", "sql", "plan", "retrieve", "grade", "answer", "__end__"}
    edges = {(e.source, e.target) for e in g.edges}
    assert {
        ("__start__", "route"),
        ("route", "sql"),
        ("route", "plan"),
        ("sql", "plan"),
        ("sql", "__end__"),
    } <= edges
    assert {("plan", "retrieve"), ("retrieve", "grade"), ("grade", "plan"), ("grade", "answer")} <= edges
    assert ("answer", "__end__") in edges
