"""Shared test fixtures.

Every test gets its own SQLite file in a pytest temporary directory, so tests
are isolated from each other and from any development database. A file is
used rather than ``:memory:`` so the tests exercise the same code path the
application does.
"""

import sqlite3
from typing import Iterator

import pytest

from app.database import connect, initialise_schema


@pytest.fixture()
def db(tmp_path) -> Iterator[sqlite3.Connection]:
    """A connection to a fresh, migrated database."""
    connection = connect(tmp_path / "test.db")
    initialise_schema(connection)
    try:
        yield connection
    finally:
        connection.close()
