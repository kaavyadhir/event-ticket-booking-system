"""Event endpoints.

Every route here requires a signed-in user; creating, changing, deleting and
adding seats additionally require an administrator, which the service layer
enforces.
"""

from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.dependencies import BookingServiceDep, CurrentUser, EventServiceDep
from app.domain.clock import is_past, parse_iso, to_iso
from app.domain.errors import ValidationError
from app.domain.models import Event, EventCategory
from app.domain.money import rupees_to_paise
from app.repositories.event_repository import EventSearchCriteria
from app.schemas import (
    AddSeatsRequest,
    BookRequest,
    BookingResponse,
    CategoryName,
    EventCreateRequest,
    EventResponse,
    EventUpdateRequest,
)

router = APIRouter(prefix="/api/events", tags=["Events"])


def present(event: Event) -> EventResponse:
    """Render an event, working out whether it has started."""
    return EventResponse.of(event, has_started=is_past(event.starts_at))


@router.get("", response_model=list[EventResponse], summary="List upcoming events")
def list_events(_: CurrentUser, events: EventServiceDep) -> list[EventResponse]:
    """Every event that has not started yet, soonest first."""
    return [present(event) for event in events.list_upcoming()]


# Declared before "/{event_id}" on purpose: FastAPI matches routes in order,
# and otherwise "search" would be read as an event id.
@router.get("/search", response_model=list[EventResponse], summary="Search events")
def search_events(
    _: CurrentUser,
    events: EventServiceDep,
    name: Annotated[str | None, Query(max_length=160)] = None,
    venue: Annotated[str | None, Query(max_length=200)] = None,
    category: Annotated[CategoryName | None, Query()] = None,
    starts_from: Annotated[str | None, Query(description="ISO 8601 timestamp")] = None,
    starts_to: Annotated[str | None, Query(description="ISO 8601 timestamp")] = None,
    min_price: Annotated[float | None, Query(ge=0, description="In rupees")] = None,
    max_price: Annotated[float | None, Query(ge=0, description="In rupees")] = None,
    include_past: Annotated[bool, Query()] = False,
) -> list[EventResponse]:
    """Find events by name, venue, category, date range or price range.

    Filters combine with AND; omitted filters are ignored.
    """
    if min_price is not None and max_price is not None and min_price > max_price:
        raise ValidationError(
            "min_price must not be greater than max_price.",
            details={"field": "min_price"},
        )

    criteria = EventSearchCriteria(
        name=name,
        venue=venue,
        category=EventCategory(category) if category else None,
        starts_from=_optional_timestamp(starts_from, "starts_from"),
        starts_to=_optional_timestamp(starts_to, "starts_to"),
        min_price_paise=(
            rupees_to_paise(min_price, field="min_price") if min_price is not None else None
        ),
        max_price_paise=(
            rupees_to_paise(max_price, field="max_price") if max_price is not None else None
        ),
        include_past=include_past,
    )

    return [present(event) for event in events.search(criteria)]


@router.get("/{event_id}", response_model=EventResponse, summary="Get one event")
def get_event(event_id: int, _: CurrentUser, events: EventServiceDep) -> EventResponse:
    return present(events.get_event(event_id))


@router.post(
    "",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an event (admin only)",
)
def create_event(
    body: EventCreateRequest, user: CurrentUser, events: EventServiceDep
) -> EventResponse:
    created = events.create_event(
        user,
        event_code=body.event_code,
        name=body.name,
        venue=body.venue,
        category=body.category,
        starts_at=body.starts_at,
        ticket_price=body.ticket_price,
        seats_available=body.seats_available,
    )
    return present(created)


@router.put("/{event_id}", response_model=EventResponse, summary="Update an event (admin only)")
def update_event(
    event_id: int,
    body: EventUpdateRequest,
    user: CurrentUser,
    events: EventServiceDep,
) -> EventResponse:
    """Update the fields supplied; anything omitted is left as it is."""
    changes = body.model_dump(exclude_unset=True, exclude_none=True)

    return present(events.update_event(user, event_id, **changes))


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an event (admin only)",
)
def delete_event(event_id: int, user: CurrentUser, events: EventServiceDep) -> Response:
    events.delete_event(user, event_id)

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{event_id}/add-seats",
    response_model=EventResponse,
    summary="Add seats to an event (admin only)",
)
def add_seats(
    event_id: int,
    body: AddSeatsRequest,
    user: CurrentUser,
    events: EventServiceDep,
) -> EventResponse:
    return present(events.add_seats(user, event_id, body.seats))


@router.post(
    "/{event_id}/book",
    response_model=BookingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Book tickets for an event",
)
def book_tickets(
    event_id: int,
    body: BookRequest,
    user: CurrentUser,
    bookings: BookingServiceDep,
    events: EventServiceDep,
) -> BookingResponse:
    """Book ``tickets`` seats, reducing the event's availability by that many."""
    booking = bookings.book(user, event_id, tickets=body.tickets)
    event = events.get_event(event_id)

    return BookingResponse.of(booking, event, has_started=is_past(event.starts_at))


def _optional_timestamp(value: str | None, field: str) -> str | None:
    """Normalise an optional ISO timestamp query parameter."""
    if value is None or value.strip() == "":
        return None

    return to_iso(parse_iso(value, field=field))
