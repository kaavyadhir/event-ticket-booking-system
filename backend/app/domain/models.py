"""Domain entities.

Plain frozen dataclasses with no database or framework awareness. The
repositories build them from rows, the services reason about them, and the
API layer renders them. Keeping them immutable means a service cannot alter
an entity by accident and leave the database disagreeing with it.

The enum values are mirrored by CHECK constraints in
:mod:`app.database`, so an unknown role, category or status is rejected by
the schema as well as by the application.
"""

from dataclasses import dataclass
from enum import Enum


class UserRole(str, Enum):
    """What a user is allowed to do."""

    USER = "USER"
    ADMIN = "ADMIN"


class EventCategory(str, Enum):
    """The kinds of event the system sells tickets for."""

    CONCERT = "concert"
    CONFERENCE = "conference"
    SPORTS = "sports"
    THEATRE = "theatre"


class BookingStatus(str, Enum):
    """Where a booking stands."""

    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class User:
    """A registered account."""

    id: int
    email: str
    password_hash: str
    full_name: str
    role: UserRole
    created_at: str

    @property
    def is_admin(self) -> bool:
        return self.role is UserRole.ADMIN


@dataclass(frozen=True)
class Event:
    """An event that tickets can be booked for.

    ``ticket_price_paise`` is an integer in minor units - see
    :mod:`app.domain.money` for why. ``starts_at`` is an ISO 8601 UTC string -
    see :mod:`app.domain.clock`.

    Capacity and availability are kept as two separate facts.
    ``total_seats`` is how big the room is; ``seats_available`` is how much of
    it is unsold. One number cannot carry both, and holding only the second
    leaves nothing to check a suspicious value against.
    """

    id: int
    event_code: str
    name: str
    venue: str
    category: EventCategory
    starts_at: str
    ticket_price_paise: int
    total_seats: int
    seats_available: int
    created_at: str
    updated_at: str

    @property
    def is_sold_out(self) -> bool:
        return self.seats_available == 0

    @property
    def seats_booked(self) -> int:
        """Seats held by confirmed bookings.

        Derived rather than stored, so it cannot drift out of step with the
        two columns it comes from.
        """
        return self.total_seats - self.seats_available


@dataclass(frozen=True)
class Booking:
    """A user's claim on a number of tickets for one event.

    ``total_price_paise`` is recorded at the moment of booking, so a later
    price change on the event never rewrites what someone was charged.
    """

    id: int
    user_id: int
    event_id: int
    tickets: int
    total_price_paise: int
    booked_at: str
    status: BookingStatus
    cancelled_at: str | None = None

    @property
    def is_cancelled(self) -> bool:
        return self.status is BookingStatus.CANCELLED
