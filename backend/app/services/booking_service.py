"""Booking and cancellation.

Every business rule in the brief that concerns tickets lives here:

* a ticket count is a whole number of at least 1 and no more than the seats
  available, and a rejected request leaves the seat count untouched
* an event that has already started cannot be booked
* a booking stores the user, the event, the ticket count, the total at the
  price in force when it was made, the time, and a status
* only the user who made a booking may cancel it, only before the event
  starts, and only once - and cancelling returns the tickets to the pool

Booking and cancelling each change two tables, so both run inside a single
transaction: either the seat count and the booking row both move, or neither
does.
"""

import sqlite3
from datetime import datetime
from typing import Any

from app.database import transaction
from app.domain.clock import is_past
from app.domain.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.domain.models import Booking, Event, User
from app.domain.money import multiply_paise
from app.repositories.booking_repository import BookingRepository
from app.repositories.event_repository import EventRepository

class BookingService:
    """Books tickets and cancels bookings."""

    def __init__(
        self,
        connection: sqlite3.Connection,
        *,
        events: EventRepository,
        bookings: BookingRepository,
    ) -> None:
        self._connection = connection
        self._events = events
        self._bookings = bookings

    # ------------------------------------------------------------------ reads

    def list_my_bookings(self, user: User) -> list[tuple[Booking, Event]]:
        """The caller's bookings, newest first, each with its event."""
        return self._bookings.list_for_user_with_events(user.id)

    def get_booking(self, user: User, booking_id: int) -> Booking:
        """Fetch one of the caller's bookings.

        Raises:
            NotFoundError: if there is no such booking.
            ForbiddenError: if it belongs to somebody else.
        """
        return self._own_booking(user, booking_id)

    # ----------------------------------------------------------------- writes

    def book(
        self, user: User, event_id: int, *, tickets: Any, now: datetime | None = None
    ) -> Booking:
        """Book tickets for an event.

        Raises:
            ValidationError: if the ticket count is not a whole number of at
                least 1.
            NotFoundError: if the event does not exist.
            ConflictError: if the event has already started, or there are not
                enough seats left.
        """
        count = _ticket_count(tickets)
        event = self._require_event(event_id)

        if is_past(event.starts_at, now=now):
            raise ConflictError(
                "This event has already started, so it can no longer be booked.",
                code="EVENT_ALREADY_STARTED",
            )

        # A friendlier error than letting the atomic reserve below fail, for
        # the ordinary case where nobody else is competing for the seats.
        if count > event.seats_available:
            raise _not_enough_seats(event.seats_available)

        total = multiply_paise(event.ticket_price_paise, count)

        with transaction(self._connection):
            # The check and the decrement happen in one UPDATE, so two
            # simultaneous bookings cannot both take the last seat. If this
            # returns False somebody else got there first.
            if not self._events.reserve_seats(event.id, count):
                current = self._events.find_by_id(event.id)
                raise _not_enough_seats(current.seats_available if current else 0)

            return self._bookings.create(
                user_id=user.id,
                event_id=event.id,
                tickets=count,
                total_price_paise=total,
            )

    def cancel(
        self, user: User, booking_id: int, *, now: datetime | None = None
    ) -> Booking:
        """Cancel one of the caller's bookings and release its tickets.

        Raises:
            NotFoundError: if the booking does not exist.
            ForbiddenError: if it belongs to somebody else.
            ConflictError: if the event has started, or the booking was
                already cancelled.
        """
        booking = self._own_booking(user, booking_id)
        event = self._require_event(booking.event_id)

        if is_past(event.starts_at, now=now):
            raise ConflictError(
                "This event has already started, so its bookings can no longer "
                "be cancelled.",
                code="EVENT_ALREADY_STARTED",
            )

        with transaction(self._connection):
            # The status check is inside the UPDATE. If this returns False the
            # booking was already cancelled, and the seats below are not
            # released a second time.
            if not self._bookings.mark_cancelled(booking.id):
                raise ConflictError(
                    "This booking has already been cancelled.",
                    code="BOOKING_ALREADY_CANCELLED",
                )

            self._events.release_seats(booking.event_id, booking.tickets)

        cancelled = self._bookings.find_by_id(booking.id)
        assert cancelled is not None  # cancelled a moment ago
        return cancelled

    # ---------------------------------------------------------------- helpers

    def _require_event(self, event_id: int) -> Event:
        event = self._events.find_by_id(event_id)
        if event is None:
            raise NotFoundError("No event with that id exists.", code="EVENT_NOT_FOUND")
        return event

    def _own_booking(self, user: User, booking_id: int) -> Booking:
        booking = self._bookings.find_by_id(booking_id)

        if booking is None:
            raise NotFoundError(
                "No booking with that id exists.", code="BOOKING_NOT_FOUND"
            )

        if booking.user_id != user.id:
            # Deliberately a 403 rather than a 404: the caller is
            # authenticated, and pretending the row is missing would make a
            # genuine mistake harder to debug. No detail of the booking is
            # revealed either way.
            raise ForbiddenError(
                "This booking belongs to another user.", code="NOT_YOUR_BOOKING"
            )

        return booking


def _ticket_count(value: Any) -> int:
    """Validate the requested number of tickets.

    The only upper bound is the number of seats available, which the caller
    checks against the event. The brief states the rule exactly that way, so
    no additional per-booking ceiling is imposed here.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(
            "tickets must be a whole number.", details={"field": "tickets"}
        )
    if value < 1:
        raise ValidationError("tickets must be at least 1.", details={"field": "tickets"})
    return value


def _not_enough_seats(available: int) -> ConflictError:
    message = (
        "This event is sold out."
        if available == 0
        else f"Only {available} seat(s) are left for this event."
    )
    return ConflictError(
        message, code="INSUFFICIENT_SEATS", details={"seats_available": available}
    )
