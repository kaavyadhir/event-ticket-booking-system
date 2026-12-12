"""Request and response models.

Pydantic validates the shape of every request body at the edge of the
application, and these models are also what FastAPI turns into the OpenAPI
documentation at ``/docs``.

Shape validation stops here. The *business* rules - unique event codes,
seats available, who may cancel - live in the service layer, which is why
those are testable without an HTTP client.

Money crosses this boundary in rupees. Inside the application it is always
integer paise; see :mod:`app.domain.money`.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.models import Booking, Event, User
from app.domain.money import paise_to_rupees

CategoryName = Literal["concert", "conference", "sports", "theatre"]


# --------------------------------------------------------------- requests


class RegisterRequest(BaseModel):
    """Body of ``POST /api/auth/register``."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254, examples=["kaavya@example.com"])
    password: str = Field(min_length=8, max_length=256, examples=["Password@123"])
    full_name: str = Field(min_length=1, max_length=120, examples=["Kaavya Dhir"])


class LoginRequest(BaseModel):
    """Body of ``POST /api/auth/login``."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class EventCreateRequest(BaseModel):
    """Body of ``POST /api/events``."""

    model_config = ConfigDict(extra="forbid")

    event_code: str = Field(min_length=1, max_length=32, examples=["ROCK-01"])
    name: str = Field(min_length=1, max_length=160, examples=["Rock Night"])
    venue: str = Field(min_length=1, max_length=200, examples=["Phoenix Arena, Pune"])
    category: CategoryName = Field(examples=["concert"])
    starts_at: str = Field(examples=["2030-03-01T18:30:00+05:30"])
    ticket_price: float = Field(ge=0, examples=[1499.55])
    seats_available: int = Field(ge=0, examples=[250])


class EventUpdateRequest(BaseModel):
    """Body of ``PUT /api/events/{event_id}``. Every field is optional."""

    model_config = ConfigDict(extra="forbid")

    event_code: str | None = Field(default=None, min_length=1, max_length=32)
    name: str | None = Field(default=None, min_length=1, max_length=160)
    venue: str | None = Field(default=None, min_length=1, max_length=200)
    category: CategoryName | None = None
    starts_at: str | None = None
    ticket_price: float | None = Field(default=None, ge=0)
    #: How big the room is. Availability is recomputed from it.
    total_seats: int | None = Field(default=None, ge=0)
    #: How many are still for sale. Capacity is adjusted to match.
    seats_available: int | None = Field(default=None, ge=0)


class BookRequest(BaseModel):
    """Body of ``POST /api/events/{event_id}/book``."""

    model_config = ConfigDict(extra="forbid")

    tickets: int = Field(ge=1, examples=[2])


class AddSeatsRequest(BaseModel):
    """Body of ``POST /api/events/{event_id}/add-seats``."""

    model_config = ConfigDict(extra="forbid")

    seats: int = Field(ge=1, examples=[50])


# -------------------------------------------------------------- responses


class UserResponse(BaseModel):
    """A user, without anything secret."""

    id: int
    email: str
    full_name: str
    role: str

    @classmethod
    def of(cls, user: User) -> "UserResponse":
        return cls(
            id=user.id, email=user.email, full_name=user.full_name, role=user.role.value
        )


class AuthResponse(BaseModel):
    """What register and login return."""

    user: UserResponse
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class EventResponse(BaseModel):
    """An event as the API presents it.

    ``is_sold_out`` and ``has_started`` are computed here so the frontend can
    disable the Book button without re-deriving the rules.
    """

    id: int
    event_code: str
    name: str
    venue: str
    category: str
    starts_at: str
    ticket_price: float
    #: Total capacity of the event.
    total_seats: int
    #: Of that capacity, how many are still unsold.
    seats_available: int
    #: Held by confirmed bookings; always total_seats - seats_available.
    seats_booked: int
    is_sold_out: bool
    has_started: bool

    @classmethod
    def of(cls, event: Event, *, has_started: bool) -> "EventResponse":
        return cls(
            id=event.id,
            event_code=event.event_code,
            name=event.name,
            venue=event.venue,
            category=event.category.value,
            starts_at=event.starts_at,
            ticket_price=float(paise_to_rupees(event.ticket_price_paise)),
            total_seats=event.total_seats,
            seats_available=event.seats_available,
            seats_booked=event.seats_booked,
            is_sold_out=event.is_sold_out,
            has_started=has_started,
        )


class BookingResponse(BaseModel):
    """A booking, with the event it is for."""

    id: int
    tickets: int
    total_price: float
    booked_at: str
    status: str
    cancelled_at: str | None
    event: EventResponse
    can_cancel: bool

    @classmethod
    def of(
        cls, booking: Booking, event: Event, *, has_started: bool
    ) -> "BookingResponse":
        return cls(
            id=booking.id,
            tickets=booking.tickets,
            total_price=float(paise_to_rupees(booking.total_price_paise)),
            booked_at=booking.booked_at,
            status=booking.status.value,
            cancelled_at=booking.cancelled_at,
            event=EventResponse.of(event, has_started=has_started),
            can_cancel=not booking.is_cancelled and not has_started,
        )


class ErrorBody(BaseModel):
    """The inner object of an error response."""

    code: str
    message: str
    details: object | None = None


class ErrorResponse(BaseModel):
    """Every failure uses this shape, so clients can branch on ``error.code``."""

    error: ErrorBody
