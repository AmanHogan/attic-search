"""Hybrid search: keyword (SQLite FTS5) and meaning (embeddings), merged with reciprocal rank fusion.

Keyword search is good at exact words, names, and numbers; meaning search
finds pages about the same thing even when the words differ. Each produces a
ranked list of pages; reciprocal rank fusion (RRF) gives every page
1 / (RRF_K + rank) points from each list it appears in, so pages that rank
well in both come out on top.
"""

import re
import sqlite3
from collections import defaultdict

import numpy as np
import ollama

from attic.core import config
from attic.pipeline import index
from attic.schemas.search import SearchHit

Ranked = tuple[str, str]
"""A ranked page: (page ID, doc ID)."""

# --- start private functions ---


def _terms(query: str) -> list[str]:
    """Lowercased words of 3+ characters (FTS5's trigram index can't match shorter ones), deduplicated."""
    return list(dict.fromkeys(w for w in re.findall(r"\w+", query.lower()) if len(w) >= 3))


def _filters(doc_type: str | None, year: int | None) -> tuple[str, list[object]]:
    """Build the SQL condition (on documents `d`) for the optional type and year filters.

    Args:
        doc_type (str | None): Only this document type.
        year (int | None): Only documents whose date range overlaps this year.

    Returns:
        tuple[str, list[object]]: SQL condition and its `?` parameters.
    """
    clauses: list[str] = ["1 = 1"]
    params: list[object] = []
    if doc_type:
        clauses.append("d.doc_type = ?")
        params.append(doc_type)
    if year:
        clauses.append("d.doc_date_start <= ? AND d.doc_date_end >= ?")
        params += [f"{year}-12-31", f"{year}-01-01"]
    return " AND ".join(clauses), params


def _keyword_ranks(
    conn: sqlite3.Connection, query: str, where: str, params: list[object], depth: int
) -> list[Ranked]:
    """Rank pages by FTS5 keyword match, best first.

    Each query word is quoted, so punctuation in the query can't break FTS5
    syntax, and words are OR'ed so a page doesn't need every word to match.

    Args:
        conn (sqlite3.Connection): Open archive database.
        query (str): The user's search text.
        where (str): Filter condition from `_filters`.
        params (list[object]): Parameters for `where`.
        depth (int): Most pages to return.

    Returns:
        list[Ranked]: (page ID, doc ID) pairs, best match first.
    """
    terms = _terms(query)
    if not terms:
        return []
    match = " OR ".join(f'"{t}"' for t in terms)
    rows = conn.execute(
        "SELECT f.page_id, f.doc_id FROM pages_fts f JOIN documents d ON d.doc_id = f.doc_id"
        f" WHERE pages_fts MATCH ? AND {where} ORDER BY f.rank LIMIT ?",
        [match, *params, depth],
    ).fetchall()
    return [(row["page_id"], row["doc_id"]) for row in rows]


def _meaning_ranks(
    conn: sqlite3.Connection, query: str, where: str, params: list[object], depth: int
) -> list[Ranked]:
    """Rank pages by embedding similarity to the query, best first.

    A page's score is its best-matching chunk. Only chunks made with the
    current embedding model are compared.

    Args:
        conn (sqlite3.Connection): Open archive database.
        query (str): The user's search text.
        where (str): Filter condition from `_filters`.
        params (list[object]): Parameters for `where`.
        depth (int): Most pages to return.

    Returns:
        list[Ranked]: (page ID, doc ID) pairs, most similar first.
    """
    rows = conn.execute(
        "SELECT c.page_id, c.doc_id, c.embedding FROM chunks c JOIN documents d ON d.doc_id = c.doc_id"
        f" WHERE c.embed_model = ? AND {where}",
        [config.EMBED_MODEL, *params],
    ).fetchall()
    if not rows:
        return []
    matrix = np.vstack([np.frombuffer(row["embedding"], dtype=np.float32) for row in rows])
    similarity = matrix @ index.embed([query], config.EMBED_QUERY_PREFIX)[0]

    ranked: list[Ranked] = []
    seen: set[str] = set()
    for i in np.argsort(-similarity):
        page_id = rows[i]["page_id"]
        if page_id not in seen:
            seen.add(page_id)
            ranked.append((page_id, rows[i]["doc_id"]))
        if len(ranked) == depth:
            break
    return ranked


def _snippet(text: str, query: str, width: int = 160) -> str:
    """Cut a short, single-line excerpt of the text around the first query word found.

    Args:
        text (str): Full page text.
        query (str): The user's search text.
        width (int): Approximate excerpt length in characters.

    Returns:
        str: The excerpt, with "…" where text was cut off.
    """
    flat = " ".join(text.split())
    lower = flat.lower()
    hits = [i for t in _terms(query) if (i := lower.find(t)) >= 0]
    start = max(0, min(hits) - width // 3) if hits else 0
    end = min(len(flat), start + width)
    return ("…" if start > 0 else "") + flat[start:end] + ("…" if end < len(flat) else "")


def _ranks(
    conn: sqlite3.Connection, query: str, doc_type: str | None, year: int | None, depth: int
) -> tuple[list[Ranked], list[Ranked]]:
    """Run keyword and meaning search for one query.

    Meaning search needs the local embedding model; if Ollama isn't reachable, it
    returns nothing and keyword search carries on alone.

    Args:
        conn (sqlite3.Connection): Open archive database.
        query (str): What to search for.
        doc_type (str | None): Only this document type.
        year (int | None): Only documents dated in this year.
        depth (int): Most pages each list returns.

    Returns:
        tuple[list[Ranked], list[Ranked]]: The keyword ranking and the meaning ranking.
    """
    where, params = _filters(doc_type, year)
    keyword = _keyword_ranks(conn, query, where, params, depth)
    try:
        meaning = _meaning_ranks(conn, query, where, params, depth)
    except (ConnectionError, ollama.ResponseError):
        meaning = []  # the embedding model isn't running: keyword matches still work
    return keyword, meaning


def _by_document(ranks: list[Ranked]) -> list[Ranked]:
    """Keep each document's best-ranked page, in rank order."""
    seen: set[str] = set()
    out: list[Ranked] = []
    for page_id, doc_id in ranks:
        if doc_id not in seen:
            seen.add(doc_id)
            out.append((page_id, doc_id))
    return out


def _hits(
    conn: sqlite3.Connection,
    query: str,
    top: list[str],
    scores: dict[str, float],
    keyword: set[str],
    meaning: set[str],
) -> list[SearchHit]:
    """Build search hits for the chosen pages, in the order given.

    Args:
        conn (sqlite3.Connection): Open archive database.
        query (str): The search text, for the snippet.
        top (list[str]): Page IDs to return, best first.
        scores (dict[str, float]): Fused score by page ID.
        keyword (set[str]): Pages keyword search found.
        meaning (set[str]): Pages meaning search found.

    Returns:
        list[SearchHit]: One hit per page.
    """
    if not top:
        return []
    marks = ", ".join("?" * len(top))
    rows = conn.execute(
        "SELECT p.page_id, p.doc_id, p.page_no, p.image_path, d.title, d.doc_type,"
        " d.doc_date_start, d.doc_date_end, r.source_filename, f.text"
        " FROM pages p JOIN documents d ON d.doc_id = p.doc_id"
        " JOIN raw_files r ON r.sha256 = p.raw_sha256"
        " LEFT JOIN pages_fts f ON f.page_id = p.page_id"
        f" WHERE p.page_id IN ({marks})",
        top,
    ).fetchall()
    by_page = {row["page_id"]: row for row in rows}
    hits = []
    for page_id in top:
        row = by_page[page_id]
        in_kw, in_mean = page_id in keyword, page_id in meaning
        hits.append(
            SearchHit(
                doc_id=row["doc_id"],
                page_id=page_id,
                page_no=row["page_no"],
                title=row["title"],
                doc_type=row["doc_type"],
                date_start=row["doc_date_start"],
                date_end=row["doc_date_end"],
                source_filename=row["source_filename"],
                image_path=row["image_path"],
                snippet=_snippet(row["text"] or "", query),
                score=scores[page_id],
                matched_by="both" if in_kw and in_mean else "keyword" if in_kw else "meaning",
            )
        )
    return hits


# --- end private functions ---


def search(
    conn: sqlite3.Connection,
    query: str,
    doc_type: str | None = None,
    year: int | None = None,
    limit: int = 10,
) -> list[SearchHit]:
    """Find the pages that best match a query, using keyword and meaning search together.

    Args:
        conn (sqlite3.Connection): Open archive database.
        query (str): What to search for, in plain words.
        doc_type (str | None): Only return documents of this type.
        year (int | None): Only return documents dated in this year (undated documents are excluded).
        limit (int): Maximum number of pages to return.

    Returns:
        list[SearchHit]: Matching pages, best first.
    """
    keyword, meaning = _ranks(conn, query, doc_type, year, config.SEARCH_CANDIDATES)
    scores: dict[str, float] = defaultdict(float)
    for ranks in (keyword, meaning):
        for rank, (page_id, _) in enumerate(ranks[: config.RRF_DEPTH], start=1):
            scores[page_id] += 1 / (config.RRF_K + rank)
    top = sorted(scores, key=lambda page_id: -scores[page_id])[:limit]
    return _hits(conn, query, top, scores, {p for p, _ in keyword}, {p for p, _ in meaning})


def search_documents(
    conn: sqlite3.Connection,
    query: str,
    doc_type: str | None = None,
    year: int | None = None,
    limit: int = 10,
) -> list[SearchHit]:
    """Find the documents that best match a query, each represented by its best page.

    Each ranking is collapsed to documents before the two are merged. A long book
    then counts once, however many of its pages match, and short documents such as a
    one-page exam can still make the list.

    Args:
        conn (sqlite3.Connection): Open archive database.
        query (str): What to search for, in plain words.
        doc_type (str | None): Only return documents of this type.
        year (int | None): Only return documents dated in this year.
        limit (int): Maximum number of documents to return.

    Returns:
        list[SearchHit]: One page per document, best document first; `score` is the document's.
    """
    keyword, meaning = _ranks(conn, query, doc_type, year, config.DOC_SEARCH_PAGES)
    scores: dict[str, float] = defaultdict(float)
    page_of: dict[str, tuple[int, str]] = {}  # doc ID -> (best rank seen, that page)
    for ranks in (_by_document(keyword), _by_document(meaning)):
        for rank, (page_id, doc_id) in enumerate(ranks[: config.DOC_RRF_DEPTH], start=1):
            scores[doc_id] += 1 / (config.RRF_K + rank)
            if doc_id not in page_of or rank < page_of[doc_id][0]:
                page_of[doc_id] = (rank, page_id)
    docs = sorted(scores, key=lambda doc_id: -scores[doc_id])[:limit]
    top = [page_of[d][1] for d in docs]
    page_scores = {page_of[d][1]: scores[d] for d in docs}
    return _hits(conn, query, top, page_scores, {p for p, _ in keyword}, {p for p, _ in meaning})
