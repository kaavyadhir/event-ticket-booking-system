"""Event management.

The service answers two questions the repository deliberately does not:

* **Who may do this?** Creating, changing, deleting an event and adding seats
  are administrator actions. The check lives here rather than only in the
  route, so the rule holds for every caller - including the seed script and
  any future background job.
* **Is this a valid event?** Incoming values are validated and normalised
  once, here, before they reach SQL: prices become integer paise, start times
  become UTC, text is trimmed.
"""

from typing import Any

from app.domain.clock import is_past, parse_iso, to_iso
from app.domain.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.domain.models import Event, EventCategory, User
from app.domain.money import rupees_to_paise
from app.repositories.booking_repository import BookingRepository
from app.repositories.event_repository import EventRepository, EventSearchCriteria

MAX_CODE_LENGTH = 32
MAX_NAME_LENGTH = 160
MAX_VENUE_LENGTH = 200


class EventService:
    """Creates, changes and finds events."""

    def __init__(self, events: EventRepository, *, bookings: BookingRepository) -> None:
        self._events = events
        self._bookings = bookings

    # ------------------------------------------------------------------ reads

    def get_event(self, event_id: int) -> Event:
        """Fetch one event.

        Raises:
            NotFoundError: if there is no such event.
        """
        event = self._events.find_by_id(event_id)
        if event is None:
            raise NotFoundError("No event with that id exists.", code="EVENT_NOT_FOUND")
        return event

    def list_upcoming(self) -> list[Event]:
        """Every event that has not started yet, soonest first."""
        return self._events.list_upcoming()

    def search(self, criteria: EventSearchCriteria) -> list[Event]:
        """Find events matching the supplied filters."""
        return self._events.search(criteria)

    # ----------------------------------------------------------- admin writes

    def create_event(
        self,
        actor: User,
        *,
        event_code: str,
        name: str,
        venue: str,
        category: str,
        starts_at: str,
        ticket_price: Any,
        seats_available: int,
    ) -> Event:
        """Add a new event.

        Raises:
            ForbiddenError: if the caller is not an administrator.
            ValidationError: if any detail is unacceptable.
            ConflictError: if the event code is already taken.
        """
        self._require_admin(actor)

        return self._events.create(
            event_code=_required_text(event_code, "event_code", MAX_CODE_LENGTH),
            name=_required_text(name, "name", MAX_NAME_LENGTH),
            venue=_required_text(venue, "venue", MAX_VENUE_LENGTH),
            category=_valid_category(category),
            starts_at=_valid_start_time(starts_at),
            ticket_price_paise=_valid_price(ticket_price),
            seats_available=_whole_number(seats_available, "seats_available", minimum=0),
        )

    def update_event(self, actor: User, event_id: int, **changes: Any) -> Event:
        """Change some of an event's details.

        Only the fields supplied are touched. ``ticket_price`` is accepted in
        rupees and converted, mirroring ``create_event``.

        Raises:
            ForbiddenError: if the caller is not an administrator.
            NotFoundError: if there is no such event.
            ValidationError: if any supplied value is unacceptable.
            ConflictError: if the new event code belongs to another event.
        """
        self._require_admin(actor)
        existing = self.get_event(event_id)

        validated: dict[str, Any] = {}

        if "event_code" in changes:
            validated["event_code"] = _required_text(
                changes["event_code"], "event_code", MAX_CODE_LENGTH
            )
        if "name" in changes:
            validated["name"] = _required_text(changes["name"], "name", MAX_NAME_LENGTH)
        if "venue" in changes:
            validated["venue"] = _required_text(
                changes["venue"], "venue", MAX_VENUE_LENGTH
            )
        if "category" in changes:
            validated["category"] = _valid_category(changes["category"])
        if "starts_at" in changes:
            validated["starts_at"] = _valid_start_time(
                changes["starts_at"], previous=existing.starts_at
            )
        if "ticket_price" in changes:
            validated["ticket_price_paise"] = _valid_price(changes["ticket_price"])

        if "total_seats" in changes or "seats_available" in changes:
            validated.update(self._resize(event_id, changes))

        unknown = set(changes) - {
            "event_code",
            "name",
            "venue",
            "category",
            "starts_at",
            "ticket_price",
            "total_seats",
            "seats_available",
        }
        if unknown:
            raise ValidationError(
                f"Unknown field(s): {', '.join(sorted(unknown))}.",
                details=[{"field": name, "message": "is not a field of an event."} for name in sorted(unknown)],
            )

        return self._events.update(event_id, **validated)

    def delete_event(self, actor: User, event_id: int) -> None:
        """Remove an event.

        Refused while anybody holds a confirmed booking for it. The database
        cascades deletes from events to bookings, so without this check one
        click would destroy every ticket people hold for that event, with no
        warning and no way back. Cancelled bookings do not block the delete:
        those tickets are already released.

        Raises:
            ForbiddenError: if the caller is not an administrator.
            NotFoundError: if there is no such event.
            ConflictError: if the event has confirmed bookings.
        """
        self._require_admin(actor)
        self.get_event(event_id)  # 404 before the booking check

        held = self._bookings.count_confirmed_for_event(event_id)
        if held > 0:
            raise ConflictError(
                f"This event cannot be deleted while {held} confirmed booking(s) "
                "exist. Cancel them first, or leave the event in place.",
                code="EVENT_HAS_BOOKINGS",
                details={"confirmed_bookings": held},
            )

        self._events.delete(event_id)

    def add_seats(self, actor: User, event_id: int, seats: Any) -> Event:
        """Increase an event's capacity.

        Raises:
            ForbiddenError: if the caller is not an administrator.
            ValidationError: if ``seats`` is not a positive whole number.
            NotFoundError: if there is no such event.
        """
        self._require_admin(actor)
        amount = _whole_number(seats, "seats", minimum=1)

        return self._events.add_seats(event_id, amount)

    # ---------------------------------------------------------------- helpers

    def _resize(self, event_id: int, changes: dict[str, Any]) -> dict[str, int]:
        """Work out the new capacity and availability for an event.

        Availability is never set freely: it is always capacity minus the
        tickets confirmed bookings already hold. That single rule is what
        makes a seat count checkable rather than merely plausible.

        An admin may express the change either way round:

        * ``total_seats`` - "the room holds this many" - and availability
          follows.
        * ``seats_available`` - "this many are still for sale" - and capacity
          is adjusted to match what is already sold.

        Raises:
            ConflictError: if the new capacity is smaller than the tickets
                already sold, which would mean overselling retrospectively.
            ValidationError: if both fields are given and disagree.
        """
        booked = self._bookings.count_confirmed_tickets_for_event(event_id)

        if "total_seats" in changes:
            capacity = _whole_number(changes["total_seats"], "total_seats", minimum=0)

            if capacity < booked:
                raise ConflictError(
                    f"Capacity cannot be set to {capacity}: {booked} ticket(s) are "
                    "already booked for this event.",
                    code="CAPACITY_BELOW_BOOKINGS",
                    details={"total_seats": capacity, "seats_booked": booked},
                )

            available = capacity - booked

            if "seats_available" in changes:
                stated = _whole_number(
                    changes["seats_available"], "seats_available", minimum=0
                )
                if stated != available:
                    raise ValidationError(
                        "total_seats and seats_available disagree: with "
                        f"{booked} ticket(s) booked, a capacity of {capacity} "
                        f"leaves {available} available, not {stated}. Send one "
                        "or the other.",
                        details={"field": "seats_available"},
                    )
        else:
            available = _whole_number(
                changes["seats_available"], "seats_available", minimum=0
            )
            capacity = booked + available

        return {"total_seats": capacity, "seats_available": available}

    @staticmethod
    def _require_admin(actor: User) -> None:
        if actor is None or not getattr(actor, "is_admin", False):
            raise ForbiddenError(
                "Only an administrator can manage events.", code="ADMIN_ONLY"
            )


# ---------------------------------------------------------------- validation


def _required_text(value: Any, field: str, max_length: int) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be text.", details={"field": field})

    trimmed = value.strip()

    if not trimmed:
        raise ValidationError(f"{field} is required.", details={"field": field})
    if len(trimmed) > max_length:
        raise ValidationError(
            f"{field} must be at most {max_length} characters long.",
            details={"field": field},
        )

    return trimmed


def _valid_category(value: Any) -> EventCategory:
    if not isinstance(value, (str, EventCategory)):
        raise ValidationError("category must be text.", details={"field": "category"})

    try:
        return EventCategory(str(value).strip().lower())
    except ValueError as exc:
        allowed = ", ".join(category.value for category in EventCategory)
        raise ValidationError(
            f"category must be one of: {allowed}.", details={"field": "category"}
        ) from exc


def _valid_start_time(value: Any, previous: str | None = None) -> str:
    """Normalise the start time, and refuse to schedule into the past.

    An event that has already happened cannot be scheduled, so creating one
    is rejected outright.

    ``previous`` makes editing an old event possible. The admin form posts
    every field, including the date it loaded, so re-sending an unchanged
    past date must not be read as a request to move the event there. Only a
    genuine *change* to a past date is refused.
    """
    normalised = to_iso(parse_iso(value, field="starts_at"))

    if previous is not None and normalised == previous:
        return normalised

    if is_past(normalised):
        raise ValidationError(
            "starts_at must be in the future; an event cannot be scheduled "
            "for a date that has already passed.",
            code="EVENT_STARTS_IN_PAST",
            details={"field": "starts_at"},
        )

    return normalised


def _valid_price(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValidationError(
            "ticket_price must be an amount in rupees.",
            details={"field": "ticket_price"},
        )
    return rupees_to_paise(value, field="ticket_price")


def _whole_number(value: Any, field: str, *, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(
            f"{field} must be a whole number.", details={"field": field}
        )
    if value < minimum:
        raise ValidationError(
            f"{field} must be at least {minimum}.", details={"field": field}
        )
    return value
