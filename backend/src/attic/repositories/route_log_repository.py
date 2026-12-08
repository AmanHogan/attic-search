"""SQL for `route_log`: every question asked, how it was routed, and what was answered."""

import sqlite3

from attic.core.db import now


def insert_route_log(
    conn: sqlite3.Connection, question: str, route: str, filters_json: str, sql: str | None, answer: str
) -> None:
    """Record one answered question.

    Args:
        conn (sqlite3.Connection): Open archive database.
        question (str): What was asked.
        route (str): "rag" or "sql".
        filters_json (str): The router's filters and search keywords, as JSON.
        sql (str | None): The query that ran, if any.
        answer (str): The answer text.
    """
    with conn:
        conn.execute(
            "INSERT INTO route_log (ts, query, route, filters_json, sql, answer) VALUES (?, ?, ?, ?, ?, ?)",
            (now(), question, route, filters_json, sql, answer),
        )
