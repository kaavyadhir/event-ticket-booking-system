"""Specs for the database connection and schema.

The brief requires a real database rather than an in-memory one, so the
application opens a SQLite file on disk. These specs cover the guarantees the
schema itself must provide - the ones that have to hold even if a service
layer bug lets a bad write through.
"""

import sqlite3

import pytest

from app.database import connect, initialise_schema, transaction


@pytest.fixture()
def conn(tmp_path):
    connection = connect(tmp_path / "test.db")
    initialise_schema(connection)
    yield connection
    connection.close()


def insert_user(conn, email="kaavya@example.com", role="USER"):
    conn.execute(
        "INSERT INTO users (email, password_hash, full_name, role, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (email, "scrypt$x", "Kaavya", role, "2026-12-11T00:00:00Z"),
    )


def insert_event(conn, code="ROCK-01", seats=100, category="concert", total=None):
    conn.execute(
        "INSERT INTO events (event_code, name, venue, category, starts_at,"
        " ticket_price_paise, total_seats, seats_available, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            code,
            "Rock Night",
            "Phoenix Arena",
            category,
            "2027-03-01T13:00:00Z",
            149_955,
            seats if total is None else total,
            seats,
            "2026-12-11T00:00:00Z",
            "2026-12-11T00:00:00Z",
        ),
    )


class TestConnect:
    def test_creates_the_database_file_on_disk(self, tmp_path):
        path = tmp_path / "nested" / "app.db"

        connection = connect(path)
        initialise_schema(connection)
        connection.close()

        assert path.exists(), "the database must be a real file, not in memory"

    def test_enforces_foreign_keys(self, conn):
        # SQLite leaves foreign keys off by default, which would silently
        # allow orphaned bookings.
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1

    def test_returns_rows_that_can_be_read_by_column_name(self, conn):
        insert_user(conn)

        row = conn.execute("SELECT email FROM users").fetchone()

        assert row["email"] == "kaavya@example.com"


class TestSchema:
    def test_creates_the_three_tables(self, conn):
        names = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }

        assert {"users", "events", "bookings"} <= names

    def test_can_be_run_twice_without_error(self, conn):
        initialise_schema(conn)  # must be idempotent, so startup is safe

        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


class TestUserConstraints:
    def test_rejects_a_duplicate_email(self, conn):
        insert_user(conn)

        with pytest.raises(sqlite3.IntegrityError):
            insert_user(conn)

    def test_treats_emails_as_case_insensitive(self, conn):
        insert_user(conn, email="kaavya@example.com")

        with pytest.raises(sqlite3.IntegrityError):
            insert_user(conn, email="Kaavya@Example.com")

    def test_rejects_an_unknown_role(self, conn):
        with pytest.raises(sqlite3.IntegrityError):
            insert_user(conn, role="SUPERUSER")


class TestEventConstraints:
    def test_rejects_a_duplicate_event_code(self, conn):
        insert_event(conn)

        with pytest.raises(sqlite3.IntegrityError):
            insert_event(conn)

    def test_treats_event_codes_as_case_insensitive(self, conn):
        insert_event(conn, code="ROCK-01")

        with pytest.raises(sqlite3.IntegrityError):
            insert_event(conn, code="rock-01")

    def test_rejects_an_unknown_category(self, conn):
        with pytest.raises(sqlite3.IntegrityError):
            insert_event(conn, category="opera")

    def test_refuses_to_let_availability_exceed_capacity(self, conn):
        # The schema is the last line of defence for
        # seats_available <= total_seats.
        with pytest.raises(sqlite3.IntegrityError):
            insert_event(conn, seats=20, total=10)

    def test_refuses_to_let_seats_go_negative(self, conn):
        # The last line of defence behind the booking service.
        insert_event(conn, seats=1)

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE events SET seats_available = -1 WHERE event_code = 'ROCK-01'")


class TestBookingConstraints:
    def test_rejects_a_booking_for_a_user_that_does_not_exist(self, conn):
        insert_event(conn)

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO bookings (user_id, event_id, tickets, total_price_paise,"
                " booked_at, status) VALUES (?, ?, ?, ?, ?, ?)",
                (999, 1, 2, 299_910, "2026-12-11T00:00:00Z", "CONFIRMED"),
            )

    def test_rejects_a_booking_of_fewer_than_one_ticket(self, conn):
        insert_user(conn)
        insert_event(conn)

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO bookings (user_id, event_id, tickets, total_price_paise,"
                " booked_at, status) VALUES (?, ?, ?, ?, ?, ?)",
                (1, 1, 0, 0, "2026-12-11T00:00:00Z", "CONFIRMED"),
            )

    def test_rejects_an_unknown_status(self, conn):
        insert_user(conn)
        insert_event(conn)

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO bookings (user_id, event_id, tickets, total_price_paise,"
                " booked_at, status) VALUES (?, ?, ?, ?, ?, ?)",
                (1, 1, 1, 100, "2026-12-11T00:00:00Z", "PENDING"),
            )


class TestTransaction:
    def test_commits_when_the_block_completes(self, conn):
        with transaction(conn):
            insert_user(conn)

        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1

    def test_rolls_everything_back_when_the_block_raises(self, conn):
        with pytest.raises(RuntimeError):
            with transaction(conn):
                insert_user(conn)
                raise RuntimeError("something went wrong half way through")

        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
