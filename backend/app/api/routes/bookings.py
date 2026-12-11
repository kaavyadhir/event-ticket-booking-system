"""Booking endpoints.

Creating a booking lives under the event it belongs to
(``POST /api/events/{id}/book``); everything that acts on an existing
booking lives here.
"""

from fastapi import APIRouter

from app.api.dependencies import BookingServiceDep, CurrentUser, EventServiceDep
from app.domain.clock import is_past
from app.schemas import BookingResponse

router = APIRouter(prefix="/api/bookings", tags=["Bookings"])


@router.get("/me", response_model=list[BookingResponse], summary="My bookings")
def my_bookings(user: CurrentUser, bookings: BookingServiceDep) -> list[BookingResponse]:
    """Every booking the signed-in user has made, newest first.

    Cancelled bookings are included so the page can show a history; each one
    carries ``can_cancel`` so the UI does not have to re-derive the rule.
    """
    return [
        BookingResponse.of(booking, event, has_started=is_past(event.starts_at))
        for booking, event in bookings.list_my_bookings(user)
    ]


@router.post(
    "/{booking_id}/cancel",
    response_model=BookingResponse,
    summary="Cancel one of my bookings",
)
def cancel_booking(
    booking_id: int,
    user: CurrentUser,
    bookings: BookingServiceDep,
    events: EventServiceDep,
) -> BookingResponse:
    """Cancel a booking and return its tickets to the event.

    Only the user who made the booking may cancel it, only before the event
    starts, and only once.
    """
    cancelled = bookings.cancel(user, booking_id)
    event = events.get_event(cancelled.event_id)

    return BookingResponse.of(cancelled, event, has_started=is_past(event.starts_at))
