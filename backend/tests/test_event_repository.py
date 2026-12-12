"""Specs for the event repository.

Besides ordinary CRUD this is where the two interesting pieces of SQL live:
the search query the brief asks for, and the conditional seat update that
stops an event from being oversold.
"""

import pytest

from app.domain.errors import ConflictError, NotFoundError
from app.domain.models import Event, EventCategory
from app.repositories.event_repository import EventRepository, EventSearchCriteria


@pytest.fixture()
def events(db) -> EventRepository:
    return EventRepository(db)


@pytest.fixture()
def make_event(events):
    def _make(
        event_code="ROCK-01",
        name="Rock Night",
        venue="Phoenix Arena, Pune",
        category=EventCategory.CONCERT,
        starts_at="2027-03-01T13:00:00Z",
        ticket_price_paise=149_955,
        seats_available=100,
    ) -> Event:
        return events.create(
            event_code=event_code,
            name=name,
            venue=venue,
            category=category,
            starts_at=starts_at,
            ticket_price_paise=ticket_price_paise,
            seats_available=seats_available,
        )

    return _make


class TestCreate:
    def test_returns_the_stored_event(self, make_event):
        event = make_event()

        assert event.id > 0
        assert event.event_code == "ROCK-01"
        assert event.category is EventCategory.CONCERT
        assert event.ticket_price_paise == 149_955
        assert event.seats_available == 100

    def test_capacity_starts_equal_to_availability(self, make_event):
        event = make_event(seats_available=250)

        assert event.total_seats == 250
        assert event.seats_booked == 0

    def test_rejects_a_duplicate_event_code(self, make_event):
        make_event(event_code="ROCK-01")

        with pytest.raises(ConflictError) as caught:
            make_event(event_code="ROCK-01", name="Another Show")

        assert caught.value.code == "EVENT_CODE_ALREADY_EXISTS"

    def test_treats_event_codes_as_case_insensitive(self, make_event):
        make_event(event_code="ROCK-01")

        with pytest.raises(ConflictError):
            make_event(event_code="rock-01")


class TestFind:
    def test_finds_by_id(self, events, make_event):
        created = make_event()

        assert events.find_by_id(created.id) == created

    def test_finds_by_code_case_insensitively(self, events, make_event):
        created = make_event(event_code="ROCK-01")

        assert events.find_by_code("rock-01") == created

    def test_returns_none_when_missing(self, events):
        assert events.find_by_id(9_999) is None
        assert events.find_by_code("NOPE") is None


class TestUpdate:
    def test_changes_only_the_fields_supplied(self, events, make_event):
        created = make_event(name="Rock Night", venue="Phoenix Arena, Pune")

        updated = events.update(created.id, name="Rock Night 2027")

        assert updated.name == "Rock Night 2027"
        assert updated.venue == created.venue
        assert updated.event_code == created.event_code

    def test_can_change_the_event_code(self, events, make_event):
        created = make_event(event_code="ROCK-01")

        assert events.update(created.id, event_code="ROCK-02").event_code == "ROCK-02"

    def test_rejects_an_event_code_another_event_already_uses(self, events, make_event):
        make_event(event_code="ROCK-01")
        second = make_event(event_code="JAZZ-01", name="Jazz Evening")

        with pytest.raises(ConflictError) as caught:
            events.update(second.id, event_code="ROCK-01")

        assert caught.value.code == "EVENT_CODE_ALREADY_EXISTS"

    def test_allows_an_event_to_keep_its_own_code(self, events, make_event):
        created = make_event(event_code="ROCK-01")

        assert events.update(created.id, event_code="ROCK-01").event_code == "ROCK-01"

    def test_raises_when_the_event_does_not_exist(self, events):
        with pytest.raises(NotFoundError):
            events.update(9_999, name="Nothing")

    def test_returns_the_event_unchanged_when_given_no_fields(self, events, make_event):
        created = make_event()

        assert events.update(created.id).name == created.name


class TestDelete:
    def test_removes_the_event(self, events, make_event):
        created = make_event()

        events.delete(created.id)

        assert events.find_by_id(created.id) is None

    def test_raises_when_the_event_does_not_exist(self, events):
        with pytest.raises(NotFoundError):
            events.delete(9_999)


class TestListUpcoming:
    def test_excludes_events_that_have_already_started(self, events, make_event):
        make_event(event_code="PAST-01", starts_at="2020-01-01T10:00:00Z")
        upcoming = make_event(event_code="FUTURE-01", starts_at="2030-01-01T10:00:00Z")

        found = events.list_upcoming(now="2026-12-11T00:00:00Z")

        assert [event.id for event in found] == [upcoming.id]

    def test_orders_by_start_time_soonest_first(self, events, make_event):
        later = make_event(event_code="B", starts_at="2030-06-01T10:00:00Z")
        sooner = make_event(event_code="A", starts_at="2030-01-01T10:00:00Z")

        found = events.list_upcoming(now="2026-12-11T00:00:00Z")

        assert [event.id for event in found] == [sooner.id, later.id]


class TestSearch:
    @pytest.fixture(autouse=True)
    def catalogue(self, make_event):
        self.rock = make_event(
            event_code="ROCK-01",
            name="Rock Night",
            venue="Phoenix Arena, Pune",
            category=EventCategory.CONCERT,
            starts_at="2030-03-01T13:00:00Z",
            ticket_price_paise=150_000,
        )
        self.tech = make_event(
            event_code="TECH-01",
            name="Tech Conference",
            venue="Convention Centre, Bengaluru",
            category=EventCategory.CONFERENCE,
            starts_at="2030-04-15T04:30:00Z",
            ticket_price_paise=500_000,
        )
        self.match = make_event(
            event_code="CRIC-01",
            name="Cricket Final",
            venue="Chinnaswamy Stadium, Bengaluru",
            category=EventCategory.SPORTS,
            starts_at="2030-05-20T09:00:00Z",
            ticket_price_paise=80_000,
        )

    def test_matches_part_of_the_name_case_insensitively(self, events):
        found = events.search(EventSearchCriteria(name="rock"))

        assert [event.id for event in found] == [self.rock.id]

    def test_matches_part_of_the_venue(self, events):
        found = events.search(EventSearchCriteria(venue="bengaluru"))

        assert {event.id for event in found} == {self.tech.id, self.match.id}

    def test_filters_by_category(self, events):
        found = events.search(EventSearchCriteria(category=EventCategory.SPORTS))

        assert [event.id for event in found] == [self.match.id]

    def test_filters_by_date_range_inclusively(self, events):
        found = events.search(
            EventSearchCriteria(
                starts_from="2030-04-15T04:30:00Z", starts_to="2030-05-20T09:00:00Z"
            )
        )

        assert {event.id for event in found} == {self.tech.id, self.match.id}

    def test_filters_by_price_range_inclusively(self, events):
        found = events.search(
            EventSearchCriteria(min_price_paise=80_000, max_price_paise=150_000)
        )

        assert {event.id for event in found} == {self.rock.id, self.match.id}

    def test_combines_every_filter_with_and(self, events):
        found = events.search(
            EventSearchCriteria(venue="bengaluru", max_price_paise=100_000)
        )

        assert [event.id for event in found] == [self.match.id]

    def test_returns_everything_upcoming_when_no_filter_is_given(self, events):
        assert len(events.search(EventSearchCriteria())) == 3

    def test_returns_an_empty_list_when_nothing_matches(self, events):
        assert events.search(EventSearchCriteria(name="opera")) == []

    def test_escapes_wildcards_so_they_are_treated_as_text(self, events):
        # A bare "%" must not behave as "match everything".
        assert events.search(EventSearchCriteria(name="%")) == []

    def test_hides_past_events_by_default(self, events, make_event):
        make_event(event_code="OLD-01", name="Rock Night", starts_at="2020-01-01T10:00:00Z")

        found = events.search(EventSearchCriteria(name="rock"), now="2026-12-11T00:00:00Z")

        assert [event.id for event in found] == [self.rock.id]

    def test_can_include_past_events_when_asked(self, events, make_event):
        old = make_event(event_code="OLD-01", name="Rock Night", starts_at="2020-01-01T10:00:00Z")

        found = events.search(
            EventSearchCriteria(name="rock", include_past=True), now="2026-12-11T00:00:00Z"
        )

        assert {event.id for event in found} == {self.rock.id, old.id}


class TestSeatMovements:
    def test_reserve_seats_decreases_the_count(self, events, make_event):
        created = make_event(seats_available=10)

        assert events.reserve_seats(created.id, 3) is True
        assert events.find_by_id(created.id).seats_available == 7

    def test_reserve_seats_leaves_capacity_alone(self, events, make_event):
        created = make_event(seats_available=10)

        events.reserve_seats(created.id, 3)
        reloaded = events.find_by_id(created.id)

        assert reloaded.total_seats == 10
        assert reloaded.seats_booked == 3

    def test_reserve_seats_refuses_to_oversell(self, events, make_event):
        created = make_event(seats_available=2)

        assert events.reserve_seats(created.id, 3) is False
        assert events.find_by_id(created.id).seats_available == 2

    def test_reserve_seats_can_take_the_last_seat(self, events, make_event):
        created = make_event(seats_available=3)

        assert events.reserve_seats(created.id, 3) is True
        assert events.find_by_id(created.id).seats_available == 0

    def test_reserve_seats_reports_failure_for_an_unknown_event(self, events):
        assert events.reserve_seats(9_999, 1) is False

    def test_two_bookings_cannot_both_take_the_last_seat(self, events, make_event):
        # The check and the decrement happen in one statement, so a second
        # caller reading the same count cannot also succeed.
        created = make_event(seats_available=1)

        first = events.reserve_seats(created.id, 1)
        second = events.reserve_seats(created.id, 1)

        assert (first, second) == (True, False)
        assert events.find_by_id(created.id).seats_available == 0

    def test_release_seats_returns_them_to_the_pool(self, events, make_event):
        created = make_event(seats_available=10)
        events.reserve_seats(created.id, 4)

        events.release_seats(created.id, 4)

        assert events.find_by_id(created.id).seats_available == 10

    def test_add_seats_increases_capacity_and_availability_together(
        self, events, make_event
    ):
        created = make_event(seats_available=10)
        events.reserve_seats(created.id, 4)

        updated = events.add_seats(created.id, 50)

        assert updated.total_seats == 60
        assert updated.seats_available == 56
        assert updated.seats_booked == 4

    def test_add_seats_raises_for_an_unknown_event(self, events):
        with pytest.raises(NotFoundError):
            events.add_seats(9_999, 50)
