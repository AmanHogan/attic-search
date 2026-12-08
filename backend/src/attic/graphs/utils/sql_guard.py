"""Run model-written SQL safely.

`check_sql` screens a generated query and gives the model clear errors to fix;
`run_sql` runs it on its own read-only, views-only, time-limited connection, where
SQLite's authorizer is what actually enforces the rules.
"""

import re
import sqlite3
import time
from pathlib import Path

from attic.core import config
from attic.core.db import connect
from attic.schemas.ask import SqlValue

# --- start private functions ---


def _authorize(action: int, arg1: str | None, arg2: str | None, db: str | None, source: str | None) -> int:
    """SQLite authorizer: allow only reading the allowed views (and tables read through them).

    Args:
        action (int): What SQLite is about to do (an SQLITE_* action code).
        arg1 (str | None): For reads, the table name.
        arg2 (str | None): For reads, the column name; for functions, the function name.
        db (str | None): Database name ("main").
        source (str | None): The view or trigger responsible for the access, if any.

    Returns:
        int: `sqlite3.SQLITE_OK` to allow, `sqlite3.SQLITE_DENY` to refuse.
    """
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and (arg1 in config.SQL_VIEWS or source in config.SQL_VIEWS):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


# --- end private functions ---


def check_sql(sql: str) -> str:
    """Reject anything but a single SELECT / WITH statement.

    This is a first line of defense with clear error messages; the SQLite
    authorizer in `run_sql` is what actually enforces read-only, views-only access.

    Args:
        sql (str): Query from the model.

    Returns:
        str: The query, trimmed, without a trailing semicolon.

    Raises:
        ValueError: If it isn't exactly one SELECT or WITH statement.
    """
    cleaned = re.sub(r"^```(?:sql)?|```$", "", sql.strip()).strip().rstrip(";").strip()
    if not re.match(r"(?is)^(select|with)\b", cleaned):
        raise ValueError("only a single SELECT (or WITH ... SELECT) statement is allowed")
    if not sqlite3.complete_statement(cleaned + ";") or ";" in cleaned:
        raise ValueError("only one statement is allowed")
    return cleaned


def run_sql(db_path: Path, sql: str) -> list[dict[str, SqlValue]]:
    """Run a generated query on its own read-only, views-only, time-limited connection.

    Args:
        db_path (Path): Archive database file.
        sql (str): Query that passed `check_sql`.

    Returns:
        list[dict[str, SqlValue]]: Up to `SQL_MAX_ROWS` rows, as column -> value.

    Raises:
        sqlite3.Error: If the query is invalid, not allowed, or too slow.
    """
    conn = connect(db_path)
    try:
        conn.execute("PRAGMA query_only = ON")
        deadline = time.monotonic() + config.SQL_TIMEOUT_SECONDS
        conn.set_progress_handler(lambda: int(time.monotonic() > deadline), 10_000)
        conn.set_authorizer(_authorize)
        cursor = conn.execute(sql)
        columns = [c[0] for c in cursor.description]
        return [dict(zip(columns, row, strict=True)) for row in cursor.fetchmany(config.SQL_MAX_ROWS)]
    finally:
        conn.close()
