"""Database connection and schema.

The application stores its data in a SQLite **file**, not an in-memory
database, as the brief requires. SQLite is reached through Python's
standard-library ``sqlite3`` driver behind a repository layer rather than an
ORM, which keeps the SQL visible and the dependency list short.

Two settings are worth knowing about:

``PRAGMA foreign_keys = ON``
    SQLite leaves referential integrity switched off by default. Without this
    a booking could outlive the event it points at.

``isolation_level = None``
    Turns off the driver's implicit transaction handling so that transactions
    are started explicitly by :func:`transaction`. Booking a ticket has to be
    one atomic read-modify-write, and being explicit about where it begins is
    what makes that reviewable.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

#: Allowed values, mirrored by the enums in :mod:`app.domain.models`.
#: They are written into CHECK constraints so the database rejects bad data
#: even if a bug lets it past the service layer.
SCHEMA_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS users (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        email         TEXT    NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT    NOT NULL,
        full_name     TEXT    NOT NULL,
        role          TEXT    NOT NULL CHECK (role IN ('USER', 'ADMIN')),
        created_at    TEXT    NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS events (
        id                 INTEGER PRIMARY KEY AUTOINCREMENT,
        event_code         TEXT    NOT NULL UNIQUE COLLATE NOCASE,
        name               TEXT    NOT NULL,
        venue              TEXT    NOT NULL,
        category           TEXT    NOT NULL
                           CHECK (category IN ('concert', 'conference', 'sports', 'theatre')),
        starts_at          TEXT    NOT NULL,
        ticket_price_paise INTEGER NOT NULL CHECK (ticket_price_paise >= 0),
        total_seats        INTEGER NOT NULL CHECK (total_seats >= 0),
        seats_available    INTEGER NOT NULL CHECK (seats_available >= 0),
        created_at         TEXT    NOT NULL,
        updated_at         TEXT    NOT NULL,

        -- Capacity and availability are separate facts, and this is the
        -- relationship between them. Without it, nothing in the system can
        -- tell a correct seat count from a mistyped one.
        CHECK (seats_available <= total_seats)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bookings (
        id                INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id           INTEGER NOT NULL REFERENCES users (id)  ON DELETE CASCADE,
        event_id          INTEGER NOT NULL REFERENCES events (id) ON DELETE CASCADE,
        tickets           INTEGER NOT NULL CHECK (tickets >= 1),
        total_price_paise INTEGER NOT NULL CHECK (total_price_paise >= 0),
        booked_at         TEXT    NOT NULL,
        status            TEXT    NOT NULL CHECK (status IN ('CONFIRMED', 'CANCELLED')),
        cancelled_at      TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_events_starts_at ON events (starts_at)",
    "CREATE INDEX IF NOT EXISTS idx_events_category  ON events (category)",
    "CREATE INDEX IF NOT EXISTS idx_bookings_user    ON bookings (user_id, booked_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_bookings_event   ON bookings (event_id)",
)


def connect(database_path: str | Path) -> sqlite3.Connection:
    """Open a connection to the SQLite database file, creating it if needed."""
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        path,
        isolation_level=None,  # transactions are managed explicitly below
        check_same_thread=False,
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    # Write-ahead logging lets readers continue while a booking is being
    # written, which matters as soon as more than one request is in flight.
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA busy_timeout = 5000")

    return connection


def initialise_schema(connection: sqlite3.Connection) -> None:
    """Create the tables and indexes if they are not already there.

    Safe to call on every startup: every statement is ``IF NOT EXISTS``.
    """
    for statement in SCHEMA_STATEMENTS:
        connection.execute(statement)

    _add_total_seats_if_missing(connection)


def _add_total_seats_if_missing(connection: sqlite3.Connection) -> None:
    """Bring a database created before ``total_seats`` existed up to date.

    Databases created from scratch already have the column and its CHECK
    constraint. This path exists so an existing development database is not
    silently left broken; the back-filled column takes each event's current
    availability as its capacity, which is the only defensible guess.

    SQLite cannot add a CHECK constraint to an existing table, so a migrated
    database relies on the service layer for the invariant. A fresh one is
    guarded at both levels.
    """
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(events)")}

    if "total_seats" in columns:
        return

    connection.execute("ALTER TABLE events ADD COLUMN total_seats INTEGER NOT NULL DEFAULT 0")
    connection.execute("UPDATE events SET total_seats = seats_available")


@contextmanager
def transaction(connection: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Run a block inside one atomic transaction.

    ``BEGIN IMMEDIATE`` takes the write lock up front rather than on the first
    write. That is what stops two simultaneous bookings from both reading the
    same ``seats_available`` and both deciding there is room.
    """
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield connection
    except Exception:
        connection.execute("ROLLBACK")
        raise
    else:
        connection.execute("COMMIT")
