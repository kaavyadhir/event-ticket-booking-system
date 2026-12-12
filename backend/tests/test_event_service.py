"""Specs for the event service.

This layer owns two things the repository does not: who is allowed to change
events, and what counts as a valid event in the first place.
"""

from datetime import timedelta

import pytest

from app.domain.clock import now_utc, to_iso
from app.domain.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.domain.models import EventCategory, UserRole
from app.repositories.booking_repository import BookingRepository
from app.repositories.event_repository import EventRepository, EventSearchCriteria
from app.repositories.user_repository import UserRepository
from app.services.event_service import EventService


@pytest.fixture()
def bookings(db) -> BookingRepository:
    return BookingRepository(db)


@pytest.fixture()
def event_repo_direct(db) -> EventRepository:
    """The repository, for setting up states the service would not allow."""
    return EventRepository(db)


@pytest.fixture()
def events(db, bookings) -> EventService:
    return EventService(EventRepository(db), bookings=bookings)


@pytest.fixture()
def admin(db):
    return UserRepository(db).create(
        email="admin@example.com",
        password_hash="scrypt$x",
        full_name="Admin",
        role=UserRole.ADMIN,
    )


@pytest.fixture()
def customer(db):
    return UserRepository(db).create(
        email="kaavya@example.com",
        password_hash="scrypt$x",
        full_name="Kaavya",
        role=UserRole.USER,
    )


VALID = {
    "event_code": "ROCK-01",
    "name": "Rock Night",
    "venue": "Phoenix Arena, Pune",
    "category": "concert",
    "starts_at": "2030-03-01T18:30:00+05:30",
    "ticket_price": 1499.55,
    "seats_available": 100,
}


class TestCreateEvent:
    def test_an_admin_can_create_an_event(self, events, admin):
        event = events.create_event(admin, **VALID)

        assert event.event_code == "ROCK-01"
        assert event.category is EventCategory.CONCERT
        assert event.seats_available == 100

    def test_stores_the_price_as_integer_paise(self, events, admin):
        event = events.create_event(admin, **VALID)

        assert event.ticket_price_paise == 149_955

    def test_normalises_the_start_time_to_utc(self, events, admin):
        event = events.create_event(admin, **VALID)

        assert event.starts_at == "2030-03-01T13:00:00Z"

    def test_trims_surrounding_whitespace(self, events, admin):
        event = events.create_event(admin, **{**VALID, "name": "  Rock Night  "})

        assert event.name == "Rock Night"

    def test_a_customer_cannot_create_an_event(self, events, customer):
        with pytest.raises(ForbiddenError):
            events.create_event(customer, **VALID)

    def test_rejects_a_duplicate_event_code(self, events, admin):
        events.create_event(admin, **VALID)

        with pytest.raises(ConflictError) as caught:
            events.create_event(admin, **{**VALID, "name": "Another Show"})

        assert caught.value.code == "EVENT_CODE_ALREADY_EXISTS"

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("event_code", ""),
            ("event_code", "   "),
            ("name", ""),
            ("venue", ""),
            ("category", "opera"),
            ("starts_at", "not-a-date"),
            ("starts_at", "2030-03-01"),
            ("ticket_price", -1),
            ("ticket_price", 10.999),
            ("ticket_price", "free"),
            ("seats_available", -1),
            ("seats_available", 1.5),
            ("seats_available", "many"),
        ],
    )
    def test_rejects_invalid_details(self, events, admin, field, value):
        with pytest.raises(ValidationError):
            events.create_event(admin, **{**VALID, field: value})

    def test_refuses_a_start_time_in_the_past(self, events, admin):
        with pytest.raises(ValidationError) as caught:
            events.create_event(admin, **{**VALID, "starts_at": "2020-03-01T18:30:00+05:30"})

        assert caught.value.code == "EVENT_STARTS_IN_PAST"

    def test_allows_a_start_time_just_ahead_of_now(self, events, admin):
        soon = to_iso(now_utc() + timedelta(minutes=5))

        assert events.create_event(admin, **{**VALID, "starts_at": soon}).starts_at == soon

    def test_allows_a_free_event(self, events, admin):
        event = events.create_event(admin, **{**VALID, "ticket_price": 0})

        assert event.ticket_price_paise == 0

    def test_allows_an_event_that_starts_with_no_seats(self, events, admin):
        # Seats can be added later with add-seats.
        event = events.create_event(admin, **{**VALID, "seats_available": 0})

        assert event.seats_available == 0


class TestUpdateEvent:
    def test_an_admin_can_change_details(self, events, admin):
        created = events.create_event(admin, **VALID)

        updated = events.update_event(admin, created.id, name="Rock Night 2030")

        assert updated.name == "Rock Night 2030"

    def test_leaves_untouched_fields_alone(self, events, admin):
        created = events.create_event(admin, **VALID)

        updated = events.update_event(admin, created.id, name="Renamed")

        assert updated.venue == created.venue
        assert updated.ticket_price_paise == created.ticket_price_paise

    def test_converts_an_updated_price_to_paise(self, events, admin):
        created = events.create_event(admin, **VALID)

        assert events.update_event(admin, created.id, ticket_price=99.5).ticket_price_paise == 9_950

    def test_rejects_a_code_another_event_already_uses(self, events, admin):
        events.create_event(admin, **VALID)
        second = events.create_event(admin, **{**VALID, "event_code": "JAZZ-01"})

        with pytest.raises(ConflictError):
            events.update_event(admin, second.id, event_code="ROCK-01")

    def test_a_customer_cannot_update_an_event(self, events, admin, customer):
        created = events.create_event(admin, **VALID)

        with pytest.raises(ForbiddenError):
            events.update_event(customer, created.id, name="Hacked")

    def test_raises_for_an_unknown_event(self, events, admin):
        with pytest.raises(NotFoundError):
            events.update_event(admin, 9_999, name="Nothing")

    def test_changing_capacity_recomputes_what_is_available(
        self, events, admin, customer, bookings
    ):
        # 100 seats, 30 booked, capacity raised to 150 -> 120 free.
        created = events.create_event(admin, **{**VALID, "seats_available": 100})
        bookings.create(
            user_id=customer.id, event_id=created.id, tickets=30, total_price_paise=1
        )
        events.update_event(admin, created.id, seats_available=70)  # keep it honest

        updated = events.update_event(admin, created.id, total_seats=150)

        assert updated.total_seats == 150
        assert updated.seats_available == 120
        assert updated.seats_booked == 30

    def test_refuses_a_capacity_below_what_is_already_booked(
        self, events, admin, customer, bookings
    ):
        created = events.create_event(admin, **{**VALID, "seats_available": 100})
        bookings.create(
            user_id=customer.id, event_id=created.id, tickets=30, total_price_paise=1
        )

        with pytest.raises(ConflictError) as caught:
            events.update_event(admin, created.id, total_seats=20)

        assert caught.value.code == "CAPACITY_BELOW_BOOKINGS"

    def test_setting_availability_adjusts_capacity_to_match(
        self, events, admin, customer, bookings
    ):
        # An admin who says "10 seats free" with 30 booked means a 40-seat room.
        created = events.create_event(admin, **{**VALID, "seats_available": 100})
        bookings.create(
            user_id=customer.id, event_id=created.id, tickets=30, total_price_paise=1
        )

        updated = events.update_event(admin, created.id, seats_available=10)

        assert updated.seats_available == 10
        assert updated.total_seats == 40
        assert updated.seats_booked == 30

    def test_the_invariant_holds_after_every_update(
        self, events, admin, customer, bookings
    ):
        created = events.create_event(admin, **{**VALID, "seats_available": 100})
        bookings.create(
            user_id=customer.id, event_id=created.id, tickets=12, total_price_paise=1
        )

        for change in ({"total_seats": 200}, {"seats_available": 5}, {"total_seats": 60}):
            updated = events.update_event(admin, created.id, **change)
            assert updated.seats_available == updated.total_seats - 12

    def test_refuses_to_move_an_event_into_the_past(self, events, admin):
        created = events.create_event(admin, **VALID)

        with pytest.raises(ValidationError) as caught:
            events.update_event(admin, created.id, starts_at="2020-01-01T10:00:00Z")

        assert caught.value.code == "EVENT_STARTS_IN_PAST"

    def test_a_past_event_can_still_be_edited_without_touching_its_date(
        self, events, admin, event_repo_direct
    ):
        # Correcting a typo on last month's event must not be blocked by the
        # no-past-dates rule.
        past = event_repo_direct.create(
            event_code="OLD-01",
            name="Last Month",
            venue="Somewhere",
            category=EventCategory.THEATRE,
            starts_at="2020-01-01T10:00:00Z",
            ticket_price_paise=1000,
            seats_available=10,
        )

        assert events.update_event(admin, past.id, name="Last Month (corrected)").name == (
            "Last Month (corrected)"
        )

    def test_resending_a_past_events_own_unchanged_date_is_accepted(
        self, events, admin, event_repo_direct
    ):
        # The admin form posts every field, including the date it loaded.
        # Re-sending an unchanged value is not a request to move the event.
        past = event_repo_direct.create(
            event_code="OLD-02",
            name="Last Month",
            venue="Somewhere",
            category=EventCategory.THEATRE,
            starts_at="2020-01-01T10:00:00Z",
            ticket_price_paise=1000,
            seats_available=10,
        )

        updated = events.update_event(
            admin, past.id, name="Renamed", starts_at="2020-01-01T10:00:00Z"
        )

        assert updated.name == "Renamed"
        assert updated.starts_at == "2020-01-01T10:00:00Z"

    def test_rejects_an_invalid_new_value(self, events, admin):
        created = events.create_event(admin, **VALID)

        with pytest.raises(ValidationError):
            events.update_event(admin, created.id, ticket_price=-5)


class TestDeleteEvent:
    def test_an_admin_can_delete_an_event(self, events, admin):
        created = events.create_event(admin, **VALID)

        events.delete_event(admin, created.id)

        with pytest.raises(NotFoundError):
            events.get_event(created.id)

    def test_a_customer_cannot_delete_an_event(self, events, admin, customer):
        created = events.create_event(admin, **VALID)

        with pytest.raises(ForbiddenError):
            events.delete_event(customer, created.id)

    def test_raises_for_an_unknown_event(self, events, admin):
        with pytest.raises(NotFoundError):
            events.delete_event(admin, 9_999)

    def test_refuses_to_delete_an_event_that_has_confirmed_bookings(
        self, events, admin, customer, bookings
    ):
        # Deleting would cascade and destroy the bookings. People have paid
        # for those; losing them silently is not an acceptable outcome.
        created = events.create_event(admin, **VALID)
        bookings.create(
            user_id=customer.id,
            event_id=created.id,
            tickets=2,
            total_price_paise=299_910,
        )

        with pytest.raises(ConflictError) as caught:
            events.delete_event(admin, created.id)

        assert caught.value.code == "EVENT_HAS_BOOKINGS"

    def test_the_event_and_its_bookings_survive_a_refused_delete(
        self, events, admin, customer, bookings
    ):
        created = events.create_event(admin, **VALID)
        booking = bookings.create(
            user_id=customer.id,
            event_id=created.id,
            tickets=2,
            total_price_paise=299_910,
        )

        with pytest.raises(ConflictError):
            events.delete_event(admin, created.id)

        assert events.get_event(created.id).id == created.id
        assert bookings.find_by_id(booking.id) is not None

    def test_allows_deletion_once_every_booking_is_cancelled(
        self, events, admin, customer, bookings
    ):
        created = events.create_event(admin, **VALID)
        booking = bookings.create(
            user_id=customer.id,
            event_id=created.id,
            tickets=2,
            total_price_paise=299_910,
        )
        bookings.mark_cancelled(booking.id)

        events.delete_event(admin, created.id)

        with pytest.raises(NotFoundError):
            events.get_event(created.id)


class TestAddSeats:
    def test_an_admin_can_add_seats(self, events, admin):
        created = events.create_event(admin, **{**VALID, "seats_available": 10})

        assert events.add_seats(admin, created.id, 50).seats_available == 60

    def test_a_customer_cannot_add_seats(self, events, admin, customer):
        created = events.create_event(admin, **VALID)

        with pytest.raises(ForbiddenError):
            events.add_seats(customer, created.id, 50)

    @pytest.mark.parametrize("bad", [0, -5, 1.5, "fifty", None])
    def test_rejects_a_seat_count_that_is_not_a_positive_whole_number(
        self, events, admin, bad
    ):
        created = events.create_event(admin, **VALID)

        with pytest.raises(ValidationError):
            events.add_seats(admin, created.id, bad)

    def test_raises_for_an_unknown_event(self, events, admin):
        with pytest.raises(NotFoundError):
            events.add_seats(admin, 9_999, 10)


class TestReading:
    def test_lists_only_upcoming_events(self, events, admin, db):
        EventRepository(db).create(
            event_code="PAST-01",
            name="Last Year",
            venue="Somewhere",
            category=EventCategory.CONCERT,
            starts_at="2020-01-01T10:00:00Z",
            ticket_price_paise=1000,
            seats_available=10,
        )
        upcoming = events.create_event(admin, **VALID)

        assert [event.id for event in events.list_upcoming()] == [upcoming.id]

    def test_search_passes_the_criteria_through(self, events, admin):
        events.create_event(admin, **VALID)
        events.create_event(
            admin, **{**VALID, "event_code": "TECH-01", "name": "Tech Conference", "category": "conference"}
        )

        found = events.search(EventSearchCriteria(category=EventCategory.CONFERENCE))

        assert [event.name for event in found] == ["Tech Conference"]

    def test_get_event_raises_when_missing(self, events):
        with pytest.raises(NotFoundError):
            events.get_event(9_999)
