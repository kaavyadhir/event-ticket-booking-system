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

from app.domain.clock import parse_iso, to_iso
from app.domain.errors import ForbiddenError, NotFoundError, ValidationError
from app.domain.models import Event, EventCategory, User
from app.domain.money import rupees_to_paise
from app.repositories.event_repository import EventRepository, EventSearchCriteria

MAX_CODE_LENGTH = 32
MAX_NAME_LENGTH = 160
MAX_VENUE_LENGTH = 200


class EventService:
    """Creates, changes and finds events."""

    def __init__(self, events: EventRepository) -> None:
        self._events = events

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
            validated["starts_at"] = _valid_start_time(changes["starts_at"])
        if "ticket_price" in changes:
            validated["ticket_price_paise"] = _valid_price(changes["ticket_price"])
        if "seats_available" in changes:
            validated["seats_available"] = _whole_number(
                changes["seats_available"], "seats_available", minimum=0
            )

        unknown = set(changes) - {
            "event_code",
            "name",
            "venue",
            "category",
            "starts_at",
            "ticket_price",
            "seats_available",
        }
        if unknown:
            raise ValidationError(
                f"Unknown field(s): {', '.join(sorted(unknown))}.",
                details=[{"field": name, "message": "is not a field of an event."} for name in sorted(unknown)],
            )

        # Confirm the event exists even when there is nothing to change, so
        # the caller gets a 404 rather than a silent success.
        self.get_event(event_id)

        return self._events.update(event_id, **validated)

    def delete_event(self, actor: User, event_id: int) -> None:
        """Remove an event and, by cascade, its bookings.

        Raises:
            ForbiddenError: if the caller is not an administrator.
            NotFoundError: if there is no such event.
        """
        self._require_admin(actor)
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


def _valid_start_time(value: Any) -> str:
    """Normalise the start time to the canonical UTC string.

    Note: an event in the past is allowed here. The brief's rule about past
    events applies to *booking* them, and refusing to store one would make it
    impossible to keep a historical catalogue.
    """
    return to_iso(parse_iso(value, field="starts_at"))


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
