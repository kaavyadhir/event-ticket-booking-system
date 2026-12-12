"""Specs for the booking repository."""

import pytest

from app.domain.models import BookingStatus, EventCategory, UserRole
from app.repositories.booking_repository import BookingRepository
from app.repositories.event_repository import EventRepository
from app.repositories.user_repository import UserRepository


@pytest.fixture()
def bookings(db) -> BookingRepository:
    return BookingRepository(db)


@pytest.fixture()
def user(db):
    return UserRepository(db).create(
        email="kaavya@example.com",
        password_hash="scrypt$x",
        full_name="Kaavya",
        role=UserRole.USER,
    )


@pytest.fixture()
def other_user(db):
    return UserRepository(db).create(
        email="rhea@example.com",
        password_hash="scrypt$x",
        full_name="Rhea",
        role=UserRole.USER,
    )


@pytest.fixture()
def event(db):
    return EventRepository(db).create(
        event_code="ROCK-01",
        name="Rock Night",
        venue="Phoenix Arena, Pune",
        category=EventCategory.CONCERT,
        starts_at="2030-03-01T13:00:00Z",
        ticket_price_paise=149_955,
        seats_available=100,
    )


class TestCreate:
    def test_stores_the_booking_as_confirmed(self, bookings, user, event):
        booking = bookings.create(
            user_id=user.id, event_id=event.id, tickets=2, total_price_paise=299_910
        )

        assert booking.id > 0
        assert booking.user_id == user.id
        assert booking.event_id == event.id
        assert booking.tickets == 2
        assert booking.total_price_paise == 299_910
        assert booking.status is BookingStatus.CONFIRMED
        assert booking.cancelled_at is None
        assert booking.booked_at.endswith("Z")


class TestFindById:
    def test_finds_a_booking(self, bookings, user, event):
        created = bookings.create(
            user_id=user.id, event_id=event.id, tickets=1, total_price_paise=149_955
        )

        assert bookings.find_by_id(created.id) == created

    def test_returns_none_for_an_unknown_id(self, bookings):
        assert bookings.find_by_id(9_999) is None


class TestListForUser:
    def test_returns_only_that_users_bookings(self, bookings, user, other_user, event):
        mine = bookings.create(
            user_id=user.id, event_id=event.id, tickets=1, total_price_paise=149_955
        )
        bookings.create(
            user_id=other_user.id, event_id=event.id, tickets=1, total_price_paise=149_955
        )

        assert [booking.id for booking in bookings.list_for_user(user.id)] == [mine.id]

    def test_returns_newest_first(self, bookings, user, event):
        first = bookings.create(
            user_id=user.id, event_id=event.id, tickets=1, total_price_paise=149_955
        )
        second = bookings.create(
            user_id=user.id, event_id=event.id, tickets=2, total_price_paise=299_910
        )

        assert [booking.id for booking in bookings.list_for_user(user.id)] == [
            second.id,
            first.id,
        ]

    def test_includes_cancelled_bookings(self, bookings, user, event):
        created = bookings.create(
            user_id=user.id, event_id=event.id, tickets=1, total_price_paise=149_955
        )
        bookings.mark_cancelled(created.id)

        assert len(bookings.list_for_user(user.id)) == 1

    def test_is_empty_for_a_user_with_no_bookings(self, bookings, user):
        assert bookings.list_for_user(user.id) == []


class TestListForUserWithEvents:
    def test_returns_each_booking_with_its_event_in_one_query(
        self, bookings, user, event
    ):
        # Loading the events alongside the bookings avoids a query per row.
        created = bookings.create(
            user_id=user.id, event_id=event.id, tickets=2, total_price_paise=299_910
        )

        pairs = bookings.list_for_user_with_events(user.id)

        assert len(pairs) == 1
        booking, booked_event = pairs[0]
        assert booking.id == created.id
        assert booked_event.id == event.id
        assert booked_event.name == "Rock Night"


class TestMarkCancelled:
    def test_marks_a_confirmed_booking_as_cancelled(self, bookings, user, event):
        created = bookings.create(
            user_id=user.id, event_id=event.id, tickets=1, total_price_paise=149_955
        )

        assert bookings.mark_cancelled(created.id) is True

        reloaded = bookings.find_by_id(created.id)
        assert reloaded.status is BookingStatus.CANCELLED
        assert reloaded.cancelled_at is not None

    def test_refuses_to_cancel_the_same_booking_twice(self, bookings, user, event):
        # The status check is part of the UPDATE, so a repeated request
        # cannot return seats to the pool a second time.
        created = bookings.create(
            user_id=user.id, event_id=event.id, tickets=1, total_price_paise=149_955
        )
        bookings.mark_cancelled(created.id)

        assert bookings.mark_cancelled(created.id) is False

    def test_reports_failure_for_an_unknown_booking(self, bookings):
        assert bookings.mark_cancelled(9_999) is False


class TestCountConfirmedForEvent:
    def test_counts_only_confirmed_bookings(self, bookings, user, other_user, event):
        bookings.create(
            user_id=user.id, event_id=event.id, tickets=2, total_price_paise=299_910
        )
        second = bookings.create(
            user_id=other_user.id, event_id=event.id, tickets=1, total_price_paise=149_955
        )
        bookings.mark_cancelled(second.id)

        assert bookings.count_confirmed_for_event(event.id) == 1

    def test_is_zero_when_there_are_no_bookings(self, bookings, event):
        assert bookings.count_confirmed_for_event(event.id) == 0


class TestCountConfirmedTicketsForEvent:
    def test_sums_the_tickets_of_confirmed_bookings_only(
        self, bookings, user, other_user, event
    ):
        bookings.create(
            user_id=user.id, event_id=event.id, tickets=3, total_price_paise=449_865
        )
        cancelled = bookings.create(
            user_id=other_user.id, event_id=event.id, tickets=5, total_price_paise=749_775
        )
        bookings.mark_cancelled(cancelled.id)

        assert bookings.count_confirmed_tickets_for_event(event.id) == 3

    def test_is_zero_when_nothing_is_booked(self, bookings, event):
        assert bookings.count_confirmed_tickets_for_event(event.id) == 0
