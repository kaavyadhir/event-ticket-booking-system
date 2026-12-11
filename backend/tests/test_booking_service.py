"""Specs for the booking service.

This is where the brief's business rules live, so the specs are written to
mirror them one for one:

* a ticket count must be a whole number of at least 1, and no more than the
  seats available - and a rejected request must leave the seat count alone
* an event that has already started cannot be booked
* a booking records the user, event, ticket count, total price at the time of
  booking, when it was made, and its status
* only the user who made a booking can cancel it, only before the event
  starts, only once - and cancelling returns the tickets to the pool
"""

from datetime import datetime, timezone

import pytest

from app.domain.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.domain.models import BookingStatus, EventCategory, UserRole
from app.repositories.booking_repository import BookingRepository
from app.repositories.event_repository import EventRepository
from app.repositories.user_repository import UserRepository
from app.services.booking_service import BookingService

NOW = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)
FUTURE = "2030-03-01T13:00:00Z"
PAST = "2020-03-01T13:00:00Z"


@pytest.fixture()
def event_repo(db) -> EventRepository:
    return EventRepository(db)


@pytest.fixture()
def booking_repo(db) -> BookingRepository:
    return BookingRepository(db)


@pytest.fixture()
def bookings(db, event_repo, booking_repo) -> BookingService:
    return BookingService(db, events=event_repo, bookings=booking_repo)


@pytest.fixture()
def customer(db):
    return UserRepository(db).create(
        email="kaavya@example.com",
        password_hash="scrypt$x",
        full_name="Kaavya",
        role=UserRole.USER,
    )


@pytest.fixture()
def another_customer(db):
    return UserRepository(db).create(
        email="rhea@example.com",
        password_hash="scrypt$x",
        full_name="Rhea",
        role=UserRole.USER,
    )


@pytest.fixture()
def make_event(event_repo):
    def _make(starts_at=FUTURE, seats=100, price_paise=149_955, code="ROCK-01"):
        return event_repo.create(
            event_code=code,
            name="Rock Night",
            venue="Phoenix Arena, Pune",
            category=EventCategory.CONCERT,
            starts_at=starts_at,
            ticket_price_paise=price_paise,
            seats_available=seats,
        )

    return _make


class TestBookingSucceeds:
    def test_records_every_detail_the_brief_asks_for(
        self, bookings, customer, make_event
    ):
        event = make_event(price_paise=149_955)

        booking = bookings.book(customer, event.id, tickets=3, now=NOW)

        assert booking.user_id == customer.id
        assert booking.event_id == event.id
        assert booking.tickets == 3
        assert booking.total_price_paise == 449_865  # 149_955 x 3
        assert booking.status is BookingStatus.CONFIRMED
        assert booking.booked_at.endswith("Z")

    def test_reduces_the_seats_available(self, bookings, customer, make_event, event_repo):
        event = make_event(seats=100)

        bookings.book(customer, event.id, tickets=3, now=NOW)

        assert event_repo.find_by_id(event.id).seats_available == 97

    def test_can_take_every_remaining_seat(self, bookings, customer, make_event, event_repo):
        event = make_event(seats=4)

        bookings.book(customer, event.id, tickets=4, now=NOW)

        assert event_repo.find_by_id(event.id).seats_available == 0

    def test_a_free_event_produces_a_zero_total(self, bookings, customer, make_event):
        event = make_event(price_paise=0)

        assert bookings.book(customer, event.id, tickets=2, now=NOW).total_price_paise == 0

    def test_the_total_is_frozen_at_the_price_when_booked(
        self, bookings, customer, make_event, event_repo
    ):
        # Raising the price later must not rewrite what someone was charged.
        event = make_event(price_paise=100_000)
        booking = bookings.book(customer, event.id, tickets=2, now=NOW)

        event_repo.update(event.id, ticket_price_paise=500_000)

        assert bookings.get_booking(customer, booking.id).total_price_paise == 200_000


class TestTicketCountRule:
    @pytest.mark.parametrize("bad", [0, -1, 1.5, "2", None, True])
    def test_rejects_a_count_that_is_not_a_whole_number_of_at_least_one(
        self, bookings, customer, make_event, bad
    ):
        event = make_event(seats=10)

        with pytest.raises(ValidationError):
            bookings.book(customer, event.id, tickets=bad, now=NOW)

    def test_rejects_more_tickets_than_there_are_seats(
        self, bookings, customer, make_event
    ):
        event = make_event(seats=2)

        with pytest.raises(ConflictError) as caught:
            bookings.book(customer, event.id, tickets=3, now=NOW)

        assert caught.value.code == "INSUFFICIENT_SEATS"

    def test_rejects_any_booking_for_a_sold_out_event(
        self, bookings, customer, make_event
    ):
        event = make_event(seats=0)

        with pytest.raises(ConflictError) as caught:
            bookings.book(customer, event.id, tickets=1, now=NOW)

        assert caught.value.code == "INSUFFICIENT_SEATS"

    @pytest.mark.parametrize("bad", [0, 1.5, "3", 99])
    def test_a_rejected_request_leaves_the_seat_count_untouched(
        self, bookings, customer, make_event, event_repo, bad
    ):
        event = make_event(seats=10)

        with pytest.raises((ValidationError, ConflictError)):
            bookings.book(customer, event.id, tickets=bad, now=NOW)

        assert event_repo.find_by_id(event.id).seats_available == 10

    def test_no_booking_row_is_written_when_the_request_is_rejected(
        self, bookings, customer, make_event, booking_repo
    ):
        event = make_event(seats=1)

        with pytest.raises(ConflictError):
            bookings.book(customer, event.id, tickets=5, now=NOW)

        assert booking_repo.list_for_user(customer.id) == []


class TestPastEventRule:
    def test_an_event_that_has_started_cannot_be_booked(
        self, bookings, customer, make_event
    ):
        event = make_event(starts_at=PAST)

        with pytest.raises(ConflictError) as caught:
            bookings.book(customer, event.id, tickets=1, now=NOW)

        assert caught.value.code == "EVENT_ALREADY_STARTED"

    def test_an_event_starting_exactly_now_has_started(
        self, bookings, customer, make_event
    ):
        event = make_event(starts_at="2027-01-01T12:00:00Z")

        with pytest.raises(ConflictError):
            bookings.book(customer, event.id, tickets=1, now=NOW)

    def test_an_event_starting_a_second_from_now_can_still_be_booked(
        self, bookings, customer, make_event
    ):
        event = make_event(starts_at="2027-01-01T12:00:01Z")

        assert bookings.book(customer, event.id, tickets=1, now=NOW).tickets == 1

    def test_seats_are_untouched_when_the_event_has_started(
        self, bookings, customer, make_event, event_repo
    ):
        event = make_event(starts_at=PAST, seats=10)

        with pytest.raises(ConflictError):
            bookings.book(customer, event.id, tickets=1, now=NOW)

        assert event_repo.find_by_id(event.id).seats_available == 10


class TestUnknownEvent:
    def test_booking_an_event_that_does_not_exist(self, bookings, customer):
        with pytest.raises(NotFoundError):
            bookings.book(customer, 9_999, tickets=1, now=NOW)


class TestListMyBookings:
    def test_returns_only_the_callers_bookings_with_their_events(
        self, bookings, customer, another_customer, make_event
    ):
        event = make_event()
        mine = bookings.book(customer, event.id, tickets=1, now=NOW)
        bookings.book(another_customer, event.id, tickets=1, now=NOW)

        rows = bookings.list_my_bookings(customer)

        assert len(rows) == 1
        booking, booked_event = rows[0]
        assert booking.id == mine.id
        assert booked_event.name == "Rock Night"


class TestGetBooking:
    def test_the_owner_can_read_their_booking(self, bookings, customer, make_event):
        event = make_event()
        created = bookings.book(customer, event.id, tickets=1, now=NOW)

        assert bookings.get_booking(customer, created.id).id == created.id

    def test_another_user_cannot_read_it(
        self, bookings, customer, another_customer, make_event
    ):
        event = make_event()
        created = bookings.book(customer, event.id, tickets=1, now=NOW)

        with pytest.raises(ForbiddenError):
            bookings.get_booking(another_customer, created.id)

    def test_unknown_booking(self, bookings, customer):
        with pytest.raises(NotFoundError):
            bookings.get_booking(customer, 9_999)


class TestCancellation:
    def test_marks_the_booking_cancelled(self, bookings, customer, make_event):
        event = make_event()
        created = bookings.book(customer, event.id, tickets=2, now=NOW)

        cancelled = bookings.cancel(customer, created.id, now=NOW)

        assert cancelled.status is BookingStatus.CANCELLED
        assert cancelled.cancelled_at is not None

    def test_returns_the_tickets_to_the_pool(
        self, bookings, customer, make_event, event_repo
    ):
        event = make_event(seats=10)
        created = bookings.book(customer, event.id, tickets=4, now=NOW)
        assert event_repo.find_by_id(event.id).seats_available == 6

        bookings.cancel(customer, created.id, now=NOW)

        assert event_repo.find_by_id(event.id).seats_available == 10

    def test_only_the_user_who_booked_can_cancel(
        self, bookings, customer, another_customer, make_event, event_repo
    ):
        event = make_event(seats=10)
        created = bookings.book(customer, event.id, tickets=2, now=NOW)

        with pytest.raises(ForbiddenError):
            bookings.cancel(another_customer, created.id, now=NOW)

        assert event_repo.find_by_id(event.id).seats_available == 8

    def test_a_booking_cannot_be_cancelled_twice(self, bookings, customer, make_event):
        event = make_event()
        created = bookings.book(customer, event.id, tickets=1, now=NOW)
        bookings.cancel(customer, created.id, now=NOW)

        with pytest.raises(ConflictError) as caught:
            bookings.cancel(customer, created.id, now=NOW)

        assert caught.value.code == "BOOKING_ALREADY_CANCELLED"

    def test_cancelling_twice_does_not_return_the_seats_twice(
        self, bookings, customer, make_event, event_repo
    ):
        event = make_event(seats=10)
        created = bookings.book(customer, event.id, tickets=3, now=NOW)
        bookings.cancel(customer, created.id, now=NOW)

        with pytest.raises(ConflictError):
            bookings.cancel(customer, created.id, now=NOW)

        assert event_repo.find_by_id(event.id).seats_available == 10

    def test_cannot_cancel_once_the_event_has_started(
        self, bookings, customer, make_event, event_repo
    ):
        event = make_event(starts_at="2027-01-01T18:00:00Z", seats=10)
        created = bookings.book(customer, event.id, tickets=2, now=NOW)
        after_the_start = datetime(2027, 1, 1, 18, 30, tzinfo=timezone.utc)

        with pytest.raises(ConflictError) as caught:
            bookings.cancel(customer, created.id, now=after_the_start)

        assert caught.value.code == "EVENT_ALREADY_STARTED"
        assert event_repo.find_by_id(event.id).seats_available == 8

    def test_cancelling_an_unknown_booking(self, bookings, customer):
        with pytest.raises(NotFoundError):
            bookings.cancel(customer, 9_999, now=NOW)

    def test_the_seat_can_be_booked_again_afterwards(
        self, bookings, customer, another_customer, make_event
    ):
        event = make_event(seats=1)
        created = bookings.book(customer, event.id, tickets=1, now=NOW)
        bookings.cancel(customer, created.id, now=NOW)

        assert bookings.book(another_customer, event.id, tickets=1, now=NOW).tickets == 1
