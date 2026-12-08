"""SQL for archive counts."""

import sqlite3
from typing import Literal

CountedTable = Literal["documents", "pages", "raw_files"]
"""Tables whose rows are counted for the stats."""


def count_rows(conn: sqlite3.Connection, table: CountedTable) -> int:
    """Rows in one table."""
    return int(conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0])


def job_counts(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Jobs by stage and status."""
    return conn.execute(
        "SELECT stage, status, count(*) AS n FROM jobs GROUP BY 1, 2 ORDER BY 1, 2"
    ).fetchall()


def type_counts(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Documents by type, most common first; not-yet-extracted ones as "unextracted"."""
    return conn.execute(
        "SELECT coalesce(doc_type, 'unextracted') AS doc_type, count(*) AS n"
        " FROM documents GROUP BY 1 ORDER BY n DESC"
    ).fetchall()


def year_counts(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Dated documents by year, newest first."""
    return conn.execute(
        "SELECT substr(doc_date_start, 1, 4) AS year, count(*) AS n FROM documents"
        " WHERE doc_date_start IS NOT NULL GROUP BY 1 ORDER BY 1 DESC"
    ).fetchall()
