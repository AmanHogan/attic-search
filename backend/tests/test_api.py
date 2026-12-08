import sqlite3
import warnings
from collections.abc import Callable, Iterator

import pytest

from attic.core.config import Paths
from attic.core.dependencies import get_archive_paths
from attic.main import app
from attic.pipeline.extract import AmountFacts, DocFacts

with warnings.catch_warnings():
    warnings.simplefilter("ignore")  # starlette's httpx deprecation notice
    from fastapi.testclient import TestClient

DOCS = [
    (
        "oil.pdf",
        "JIFFY LUBE oil change synthetic total 45.99",
        DocFacts(
            doc_type="receipt",
            title="Oil change",
            date_start="2024-03-05",
            date_end="2024-03-05",
            people=[],
            tags=["car"],
            summary="",
            sensitive=False,
            amount=AmountFacts(
                party="Jiffy Lube",
                date="2024-03-05",
                total=45.99,
                odometer=None,
                service=None,
                category="car",
            ),
        ),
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
"""A receipt and a letter, run through the full pipeline."""


@pytest.fixture
def client(
    paths: Paths, conn: sqlite3.Connection, build_archive: Callable[..., None]
) -> Iterator[TestClient]:
    """The API over a two-document archive.

    Args:
        paths (Paths): Temporary archive locations.
        conn (sqlite3.Connection): Initialized test database.
        build_archive (Callable[..., None]): Runs documents through the pipeline.

    Yields:
        TestClient: Client for the app.
    """
    build_archive(DOCS)
    app.dependency_overrides[get_archive_paths] = lambda: paths
    yield TestClient(app)
    app.dependency_overrides.clear()


def doc_id(client: TestClient, title: str) -> str:
    """The ID of the listed document with this title."""
    documents = client.get("/api/documents", params={"sort": "title"}).json()["documents"]
    return str(next(d["doc_id"] for d in documents if d["title"] == title))


def test_health_and_meta(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}
    meta = client.get("/api/meta").json()
    assert "textbook" in meta["doc_types"] and meta["amount_kinds"] == ["receipt", "estimate", "award"]


def test_stats(client: TestClient) -> None:
    stats = client.get("/api/stats").json()

    assert (stats["documents"], stats["pages"], stats["raw_files"]) == (2, 2, 2)
    assert {t["doc_type"] for t in stats["doc_types"]} == {"receipt", "letter"}
    assert [y["year"] for y in stats["years"]] == ["2024", "2019"]


def test_list_and_filter_documents(client: TestClient) -> None:
    listed = client.get("/api/documents").json()
    assert listed["total"] == 2
    assert [d["title"] for d in listed["documents"]] == ["Oil change", "Thank-you letter"]  # newest first
    assert listed["documents"][0]["amount"] == 45.99 and listed["documents"][0]["page_count"] == 1

    with_money = client.get("/api/documents", params={"has_amount": True}).json()
    assert [d["title"] for d in with_money["documents"]] == ["Oil change"]
    assert client.get("/api/documents", params={"year": 2019}).json()["total"] == 1


def test_document_detail_and_corrections(client: TestClient) -> None:
    letter = doc_id(client, "Thank-you letter")

    detail = client.get(f"/api/documents/{letter}").json()
    assert detail["people"] == ["Grandma"] and detail["amount"] is None
    assert "Dear grandma" in detail["pages"][0]["text"]

    patch = {"title": "Letter to Grandma", "tags": [" Family ", "", "Birthday"], "sensitive": True}
    assert client.patch(f"/api/documents/{letter}", json=patch).json() == {"status": "ok"}
    amount = {"kind": "award", "party": "Grandma", "amount": 20}
    assert client.put(f"/api/documents/{letter}/amount", json=amount).status_code == 200

    detail = client.get(f"/api/documents/{letter}").json()
    assert (detail["title"], detail["tags"], detail["sensitive"]) == (
        "Letter to Grandma",
        ["birthday", "family"],
        1,
    )
    assert detail["amount"]["amount"] == 20.0 and detail["amount"]["kind"] == "award"

    assert client.delete(f"/api/documents/{letter}/amount").status_code == 200
    assert client.get(f"/api/documents/{letter}").json()["amount"] is None


def test_delete_and_missing_document(client: TestClient) -> None:
    oil = doc_id(client, "Oil change")

    assert client.delete(f"/api/documents/{oil}").json() == {"status": "ok"}

    missing = client.get(f"/api/documents/{oil}")
    assert missing.status_code == 404
    assert missing.json() == {
        "error": "ResourceNotFoundError",
        "message": "Document not found",
        "detail": oil,
    }
    assert client.patch(f"/api/documents/{oil}", json={"title": "x"}).status_code == 404


def test_merge(client: TestClient) -> None:
    oil, letter = doc_id(client, "Oil change"), doc_id(client, "Thank-you letter")

    assert client.post("/api/documents/merge", json={"doc_ids": [oil]}).status_code == 422
    assert client.post("/api/documents/merge", json={"doc_ids": [oil, oil]}).status_code == 400
    merged = client.post("/api/documents/merge", json={"doc_ids": [oil, letter]}).json()
    assert merged == {"doc_id": oil, "pages": 2}


def test_search(client: TestClient) -> None:
    hits = client.get("/api/search", params={"q": "jiffy lube"}).json()["hits"]

    assert hits[0]["title"] == "Oil change"
    assert set(hits[0]) >= {"doc_id", "page_id", "page_no", "snippet", "score", "matched_by"}


def test_pages_and_raw_files(client: TestClient) -> None:
    letter = doc_id(client, "Thank-you letter")
    page_id = client.get(f"/api/documents/{letter}").json()["pages"][0]["page_id"]

    assert client.get(f"/api/pages/{page_id}/image").headers["content-type"] == "image/png"
    assert client.get(f"/api/pages/{page_id}/thumb").status_code == 200
    redirect = client.get(f"/api/pages/{page_id}/pdf", follow_redirects=False)
    assert redirect.status_code == 307 and redirect.headers["location"].endswith(".pdf#page=1")
    raw = client.get(redirect.headers["location"].split("#")[0])
    assert raw.headers["content-type"] == "application/pdf"
    assert client.get("/api/pages/nope/image").status_code == 404
    assert client.get("/api/raw/..%2Farchive.db").status_code == 404


def test_ask_graph_is_mermaid_text(client: TestClient) -> None:
    graph = client.get("/api/ask/graph")

    assert graph.headers["content-type"].startswith("text/plain")
    assert "graph TD" in graph.text and "grade" in graph.text
