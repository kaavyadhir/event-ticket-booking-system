"""Specs for time handling.

Every timestamp in this system is stored as an ISO 8601 string in UTC with a
trailing ``Z``. Keeping one canonical format matters for two reasons: times
from different client timezones compare correctly, and because the format is
fixed-width, SQLite can compare the strings directly in a WHERE clause.
"""

from datetime import datetime, timedelta, timezone

import pytest

from app.domain.clock import is_past, now_utc, parse_iso, to_iso
from app.domain.errors import ValidationError


class TestNowUtc:
    def test_returns_an_aware_datetime_in_utc(self):
        moment = now_utc()

        assert moment.tzinfo is not None
        assert moment.utcoffset() == timedelta(0)


class TestToIso:
    def test_renders_utc_with_a_trailing_z(self):
        moment = datetime(2027, 3, 1, 13, 0, 0, tzinfo=timezone.utc)

        assert to_iso(moment) == "2027-03-01T13:00:00Z"

    def test_converts_other_offsets_to_utc(self):
        ist = timezone(timedelta(hours=5, minutes=30))
        moment = datetime(2027, 3, 1, 18, 30, 0, tzinfo=ist)

        assert to_iso(moment) == "2027-03-01T13:00:00Z"

    def test_drops_sub_second_precision_for_a_fixed_width_format(self):
        moment = datetime(2027, 3, 1, 13, 0, 0, 123_456, tzinfo=timezone.utc)

        assert to_iso(moment) == "2027-03-01T13:00:00Z"

    def test_refuses_a_naive_datetime(self):
        # A datetime with no timezone is ambiguous; guessing would be a bug.
        with pytest.raises(ValidationError):
            to_iso(datetime(2027, 3, 1, 13, 0, 0))


class TestParseIso:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("2027-03-01T13:00:00Z", datetime(2027, 3, 1, 13, 0, tzinfo=timezone.utc)),
            ("2027-03-01T18:30:00+05:30", datetime(2027, 3, 1, 13, 0, tzinfo=timezone.utc)),
            ("2027-03-01T13:00:00.500Z", datetime(2027, 3, 1, 13, 0, tzinfo=timezone.utc)),
        ],
    )
    def test_parses_valid_timestamps_into_utc(self, text, expected):
        assert parse_iso(text) == expected

    @pytest.mark.parametrize(
        "bad",
        [
            "tomorrow",
            "2027-13-01T00:00:00Z",
            "2027-02-30T00:00:00Z",
            "2027-03-01",
            "2027-03-01T13:00:00",
            "",
            None,
            12345,
        ],
    )
    def test_rejects_anything_that_is_not_a_real_utc_timestamp(self, bad):
        with pytest.raises(ValidationError):
            parse_iso(bad)

    def test_round_trips_with_to_iso(self):
        text = "2027-03-01T13:00:00Z"

        assert to_iso(parse_iso(text)) == text

    def test_sorts_correctly_as_plain_strings(self):
        # This is what lets SQLite order and filter on the stored column.
        earlier = to_iso(datetime(2027, 3, 1, 9, 0, tzinfo=timezone.utc))
        later = to_iso(datetime(2027, 3, 1, 17, 0, tzinfo=timezone.utc))

        assert earlier < later


class TestIsPast:
    def test_detects_a_timestamp_before_the_reference_moment(self):
        reference = datetime(2027, 3, 1, 13, 0, tzinfo=timezone.utc)

        assert is_past("2027-03-01T12:59:59Z", now=reference) is True

    def test_treats_a_later_timestamp_as_not_past(self):
        reference = datetime(2027, 3, 1, 13, 0, tzinfo=timezone.utc)

        assert is_past("2027-03-01T13:00:01Z", now=reference) is False

    def test_treats_the_exact_moment_as_started(self):
        # An event starting exactly now has started, so it can no longer be
        # booked or cancelled.
        reference = datetime(2027, 3, 1, 13, 0, tzinfo=timezone.utc)

        assert is_past("2027-03-01T13:00:00Z", now=reference) is True

    def test_defaults_to_the_current_time(self):
        assert is_past("2000-01-01T00:00:00Z") is True
        assert is_past("2099-01-01T00:00:00Z") is False
