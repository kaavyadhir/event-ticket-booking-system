"""Data access for events.

Besides ordinary CRUD, this module owns the two pieces of SQL that carry real
weight:

``search``
    builds the filtered query the brief asks for, as one statement with bound
    parameters.

``reserve_seats``
    decrements the seat count with the availability check *inside* the UPDATE
    statement, so two simultaneous bookings cannot both pass the check.
"""

import sqlite3
from dataclasses import dataclass, field
from typing import Any

from app.domain.clock import now_utc, to_iso
from app.domain.errors import ConflictError, NotFoundError
from app.domain.models import Event, EventCategory

_COLUMNS = (
    "id, event_code, name, venue, category, starts_at,"
    " ticket_price_paise, total_seats, seats_available, created_at, updated_at"
)

#: Columns a caller is allowed to update. Whitelisting them means the column
#: names in the generated SQL can never come from user input.
_UPDATABLE_COLUMNS = frozenset(
    {
        "event_code",
        "name",
        "venue",
        "category",
        "starts_at",
        "ticket_price_paise",
        "total_seats",
        "seats_available",
    }
)

_LIKE_ESCAPE = "\\"


def _to_event(row: sqlite3.Row) -> Event:
    return Event(
        id=row["id"],
        event_code=row["event_code"],
        name=row["name"],
        venue=row["venue"],
        category=EventCategory(row["category"]),
        starts_at=row["starts_at"],
        ticket_price_paise=row["ticket_price_paise"],
        total_seats=row["total_seats"],
        seats_available=row["seats_available"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _contains_pattern(term: str) -> str:
    """Turn a search term into a safe ``LIKE`` pattern.

    Wildcards typed by the user are escaped, so searching for ``%`` looks for
    a literal percent sign instead of matching every row.
    """
    escaped = (
        term.replace(_LIKE_ESCAPE, _LIKE_ESCAPE * 2)
        .replace("%", f"{_LIKE_ESCAPE}%")
        .replace("_", f"{_LIKE_ESCAPE}_")
    )
    return f"%{escaped}%"


@dataclass(frozen=True)
class EventSearchCriteria:
    """The filters supported by :meth:`EventRepository.search`.

    Every filter is optional and they combine with AND. Past events are
    hidden unless ``include_past`` is set.
    """

    name: str | None = None
    venue: str | None = None
    category: EventCategory | None = None
    starts_from: str | None = None
    starts_to: str | None = None
    min_price_paise: int | None = None
    max_price_paise: int | None = None
    include_past: bool = False


class EventRepository:
    """Reads and writes event records."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    # ------------------------------------------------------------------ reads

    def find_by_id(self, event_id: int) -> Event | None:
        row = self._connection.execute(
            f"SELECT {_COLUMNS} FROM events WHERE id = ?", (event_id,)
        ).fetchone()
        return _to_event(row) if row else None

    def find_by_code(self, event_code: str) -> Event | None:
        row = self._connection.execute(
            f"SELECT {_COLUMNS} FROM events WHERE event_code = ? COLLATE NOCASE",
            (event_code,),
        ).fetchone()
        return _to_event(row) if row else None

    def list_upcoming(self, now: str | None = None) -> list[Event]:
        """Events that have not started yet, soonest first."""
        reference = now or to_iso(now_utc())
        rows = self._connection.execute(
            f"SELECT {_COLUMNS} FROM events WHERE starts_at > ? ORDER BY starts_at ASC",
            (reference,),
        ).fetchall()
        return [_to_event(row) for row in rows]

    def search(
        self, criteria: EventSearchCriteria, now: str | None = None
    ) -> list[Event]:
        """Find events matching every filter supplied."""
        reference = now or to_iso(now_utc())
        clauses: list[str] = []
        parameters: list[Any] = []

        if not criteria.include_past:
            clauses.append("starts_at > ?")
            parameters.append(reference)

        if criteria.name:
            clauses.append(f"name LIKE ? ESCAPE '{_LIKE_ESCAPE}'")
            parameters.append(_contains_pattern(criteria.name))

        if criteria.venue:
            clauses.append(f"venue LIKE ? ESCAPE '{_LIKE_ESCAPE}'")
            parameters.append(_contains_pattern(criteria.venue))

        if criteria.category is not None:
            clauses.append("category = ?")
            parameters.append(EventCategory(criteria.category).value)

        if criteria.starts_from:
            clauses.append("starts_at >= ?")
            parameters.append(criteria.starts_from)

        if criteria.starts_to:
            clauses.append("starts_at <= ?")
            parameters.append(criteria.starts_to)

        if criteria.min_price_paise is not None:
            clauses.append("ticket_price_paise >= ?")
            parameters.append(criteria.min_price_paise)

        if criteria.max_price_paise is not None:
            clauses.append("ticket_price_paise <= ?")
            parameters.append(criteria.max_price_paise)

        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._connection.execute(
            f"SELECT {_COLUMNS} FROM events{where} ORDER BY starts_at ASC",
            tuple(parameters),
        ).fetchall()

        return [_to_event(row) for row in rows]

    # ----------------------------------------------------------------- writes

    def create(
        self,
        *,
        event_code: str,
        name: str,
        venue: str,
        category: EventCategory,
        starts_at: str,
        ticket_price_paise: int,
        seats_available: int,
        total_seats: int | None = None,
    ) -> Event:
        """Insert a new event.

        A new event has sold nothing, so its capacity defaults to the seats
        it is created with.

        Raises:
            ConflictError: if the event code is already taken.
        """
        capacity = seats_available if total_seats is None else total_seats
        timestamp = to_iso(now_utc())

        try:
            cursor = self._connection.execute(
                "INSERT INTO events (event_code, name, venue, category, starts_at,"
                " ticket_price_paise, total_seats, seats_available, created_at,"
                " updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    event_code,
                    name,
                    venue,
                    EventCategory(category).value,
                    starts_at,
                    ticket_price_paise,
                    capacity,
                    seats_available,
                    timestamp,
                    timestamp,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise self._code_conflict(event_code, exc) from exc

        created = self.find_by_id(int(cursor.lastrowid))
        assert created is not None  # just inserted
        return created

    def update(self, event_id: int, **changes: Any) -> Event:
        """Update the supplied fields of an event and return the new state.

        Raises:
            NotFoundError: if there is no such event.
            ConflictError: if the new event code belongs to another event.
        """
        existing = self.find_by_id(event_id)
        if existing is None:
            raise NotFoundError("No event with that id exists.", code="EVENT_NOT_FOUND")

        fields = {key: value for key, value in changes.items() if value is not None}
        unknown = set(fields) - _UPDATABLE_COLUMNS
        if unknown:
            raise ValueError(f"Cannot update unknown event fields: {sorted(unknown)}")

        if not fields:
            return existing

        if "category" in fields:
            fields["category"] = EventCategory(fields["category"]).value

        fields["updated_at"] = to_iso(now_utc())
        assignments = ", ".join(f"{column} = ?" for column in fields)

        try:
            self._connection.execute(
                f"UPDATE events SET {assignments} WHERE id = ?",
                (*fields.values(), event_id),
            )
        except sqlite3.IntegrityError as exc:
            raise self._code_conflict(str(changes.get("event_code")), exc) from exc

        updated = self.find_by_id(event_id)
        assert updated is not None  # row existed a moment ago
        return updated

    def delete(self, event_id: int) -> None:
        """Delete an event.

        Raises:
            NotFoundError: if there is no such event.
        """
        cursor = self._connection.execute("DELETE FROM events WHERE id = ?", (event_id,))

        if cursor.rowcount == 0:
            raise NotFoundError("No event with that id exists.", code="EVENT_NOT_FOUND")

    # ---------------------------------------------------------- seat movements

    def reserve_seats(self, event_id: int, tickets: int) -> bool:
        """Atomically take ``tickets`` seats, if that many are free.

        The availability check lives in the WHERE clause, so the read and the
        write are a single statement. Two concurrent callers chasing the last
        seat cannot both succeed: SQLite serialises the updates, and the
        second one matches no rows.

        Returns:
            ``True`` if the seats were taken, ``False`` if there were not
            enough (or the event does not exist). The seat count is left
            untouched on failure.
        """
        cursor = self._connection.execute(
            "UPDATE events SET seats_available = seats_available - ?, updated_at = ?"
            " WHERE id = ? AND seats_available >= ?",
            (tickets, to_iso(now_utc()), event_id, tickets),
        )

        return cursor.rowcount == 1

    def release_seats(self, event_id: int, tickets: int) -> None:
        """Return ``tickets`` seats to the pool, after a cancellation."""
        cursor = self._connection.execute(
            "UPDATE events SET seats_available = seats_available + ?, updated_at = ?"
            " WHERE id = ?",
            (tickets, to_iso(now_utc()), event_id),
        )

        if cursor.rowcount == 0:
            raise NotFoundError("No event with that id exists.", code="EVENT_NOT_FOUND")

    def add_seats(self, event_id: int, seats: int) -> Event:
        """Enlarge an event and return its new state.

        Capacity and availability both rise by the same amount: the room got
        bigger and the new seats are unsold, so the relationship between the
        two columns is unchanged.
        """
        cursor = self._connection.execute(
            "UPDATE events SET total_seats = total_seats + ?,"
            " seats_available = seats_available + ?, updated_at = ?"
            " WHERE id = ?",
            (seats, seats, to_iso(now_utc()), event_id),
        )

        if cursor.rowcount == 0:
            raise NotFoundError("No event with that id exists.", code="EVENT_NOT_FOUND")

        updated = self.find_by_id(event_id)
        assert updated is not None  # updated a moment ago
        return updated

    # ---------------------------------------------------------------- helpers

    @staticmethod
    def _code_conflict(event_code: str, exc: sqlite3.IntegrityError) -> ConflictError:
        """Translate a unique-constraint violation into a domain error."""
        if "event_code" not in str(exc):
            # Some other constraint failed; do not disguise it as a code clash.
            raise exc
        return ConflictError(
            f"An event with the code '{event_code}' already exists.",
            code="EVENT_CODE_ALREADY_EXISTS",
            details={"field": "event_code"},
        )
