"""Data access for bookings."""

import sqlite3

from app.domain.clock import now_utc, to_iso
from app.domain.models import Booking, BookingStatus, Event, EventCategory

_COLUMNS = (
    "id, user_id, event_id, tickets, total_price_paise,"
    " booked_at, status, cancelled_at"
)


def _to_booking(row: sqlite3.Row) -> Booking:
    return Booking(
        id=row["id"],
        user_id=row["user_id"],
        event_id=row["event_id"],
        tickets=row["tickets"],
        total_price_paise=row["total_price_paise"],
        booked_at=row["booked_at"],
        status=BookingStatus(row["status"]),
        cancelled_at=row["cancelled_at"],
    )


def _to_joined_event(row: sqlite3.Row) -> Event:
    """Build the event from the columns aliased in the join below."""
    return Event(
        id=row["event_id"],
        event_code=row["event_code"],
        name=row["event_name"],
        venue=row["event_venue"],
        category=EventCategory(row["event_category"]),
        starts_at=row["event_starts_at"],
        ticket_price_paise=row["event_ticket_price_paise"],
        total_seats=row["event_total_seats"],
        seats_available=row["event_seats_available"],
        created_at=row["event_created_at"],
        updated_at=row["event_updated_at"],
    )


class BookingRepository:
    """Reads and writes booking records."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def create(
        self, *, user_id: int, event_id: int, tickets: int, total_price_paise: int
    ) -> Booking:
        """Record a confirmed booking.

        The total is passed in rather than recalculated here: it is worked out
        from the ticket price at the moment of booking, so a later price
        change never rewrites what someone was charged.
        """
        cursor = self._connection.execute(
            "INSERT INTO bookings (user_id, event_id, tickets, total_price_paise,"
            " booked_at, status) VALUES (?, ?, ?, ?, ?, ?)",
            (
                user_id,
                event_id,
                tickets,
                total_price_paise,
                to_iso(now_utc()),
                BookingStatus.CONFIRMED.value,
            ),
        )

        created = self.find_by_id(int(cursor.lastrowid))
        assert created is not None  # just inserted
        return created

    def find_by_id(self, booking_id: int) -> Booking | None:
        row = self._connection.execute(
            f"SELECT {_COLUMNS} FROM bookings WHERE id = ?", (booking_id,)
        ).fetchone()
        return _to_booking(row) if row else None

    def list_for_user(self, user_id: int) -> list[Booking]:
        """Every booking a user has made, newest first.

        Cancelled bookings are included: the brief asks for a history, and the
        frontend decides what to show.
        """
        rows = self._connection.execute(
            f"SELECT {_COLUMNS} FROM bookings WHERE user_id = ?"
            " ORDER BY booked_at DESC, id DESC",
            (user_id,),
        ).fetchall()
        return [_to_booking(row) for row in rows]

    def list_for_user_with_events(self, user_id: int) -> list[tuple[Booking, Event]]:
        """A user's bookings together with the event each one is for.

        One join rather than a query per booking, so the "My Bookings" page
        costs a single round trip however long the list gets.
        """
        rows = self._connection.execute(
            "SELECT b.id, b.user_id, b.event_id, b.tickets, b.total_price_paise,"
            "       b.booked_at, b.status, b.cancelled_at,"
            "       e.event_code         AS event_code,"
            "       e.name               AS event_name,"
            "       e.venue              AS event_venue,"
            "       e.category           AS event_category,"
            "       e.starts_at          AS event_starts_at,"
            "       e.ticket_price_paise AS event_ticket_price_paise,"
            "       e.total_seats        AS event_total_seats,"
            "       e.seats_available    AS event_seats_available,"
            "       e.created_at         AS event_created_at,"
            "       e.updated_at         AS event_updated_at"
            "  FROM bookings b"
            "  JOIN events   e ON e.id = b.event_id"
            " WHERE b.user_id = ?"
            " ORDER BY b.booked_at DESC, b.id DESC",
            (user_id,),
        ).fetchall()

        return [(_to_booking(row), _to_joined_event(row)) for row in rows]

    def count_confirmed_for_event(self, event_id: int) -> int:
        """How many confirmed bookings exist for an event.

        Used to decide whether an event may be deleted: destroying bookings
        people hold is not something an admin should be able to do by
        accident.
        """
        row = self._connection.execute(
            "SELECT COUNT(*) AS total FROM bookings WHERE event_id = ? AND status = ?",
            (event_id, BookingStatus.CONFIRMED.value),
        ).fetchone()

        return int(row["total"])

    def count_confirmed_tickets_for_event(self, event_id: int) -> int:
        """How many tickets are held by confirmed bookings for an event.

        This is the figure that makes the seat count checkable:
        ``seats_available`` should always equal ``total_seats`` minus this.
        """
        row = self._connection.execute(
            "SELECT COALESCE(SUM(tickets), 0) AS total FROM bookings"
            " WHERE event_id = ? AND status = ?",
            (event_id, BookingStatus.CONFIRMED.value),
        ).fetchone()

        return int(row["total"])

    def mark_cancelled(self, booking_id: int, cancelled_at: str | None = None) -> bool:
        """Cancel a confirmed booking.

        The status check is part of the UPDATE rather than a separate read, so
        two cancellation requests for the same booking cannot both succeed and
        return its seats to the pool twice.

        Returns:
            ``True`` if this call cancelled the booking, ``False`` if it was
            already cancelled or does not exist.
        """
        cursor = self._connection.execute(
            "UPDATE bookings SET status = ?, cancelled_at = ?"
            " WHERE id = ? AND status = ?",
            (
                BookingStatus.CANCELLED.value,
                cancelled_at or to_iso(now_utc()),
                booking_id,
                BookingStatus.CONFIRMED.value,
            ),
        )

        return cursor.rowcount == 1
