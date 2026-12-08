"""FastAPI dependencies: the archive's paths and a database connection per request."""

import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends

from attic.core.config import Paths, get_paths
from attic.core.db import connect, init_db
from attic.core.exceptions import ArchiveMissingError


def get_archive_paths() -> Paths:
    """Return the archive's locations (overridden in tests).

    Returns:
        Paths: Archive locations, from `$ATTIC_HOME` or the current directory.
    """
    return get_paths()


def open_conn(paths: Paths) -> sqlite3.Connection:
    """Open the archive database, migrating it if needed.

    Args:
        paths (Paths): Archive locations.

    Returns:
        sqlite3.Connection: Open connection; the caller closes it.

    Raises:
        ArchiveMissingError: If there is no archive yet.
    """
    if not paths.db.exists():
        raise ArchiveMissingError(detail=f"no archive at {paths.archive}")
    conn = connect(paths.db)
    init_db(conn)
    return conn


def get_conn(paths: Annotated[Paths, Depends(get_archive_paths)]) -> Iterator[sqlite3.Connection]:
    """Open the archive database for one request.

    Args:
        paths (Paths): Archive locations.

    Yields:
        sqlite3.Connection: Open connection, closed when the request ends.

    Raises:
        ArchiveMissingError: If there is no archive yet.
    """
    conn = open_conn(paths)
    try:
        yield conn
    finally:
        conn.close()


DbConn = Annotated[sqlite3.Connection, Depends(get_conn)]
"""A route parameter that receives an open database connection."""

ArchivePaths = Annotated[Paths, Depends(get_archive_paths)]
"""A route parameter that receives the archive's locations."""
