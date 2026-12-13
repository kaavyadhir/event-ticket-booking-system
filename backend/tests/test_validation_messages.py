"""Specs for turning Pydantic's validation errors into human sentences.

Pydantic's own wording is written for developers: "String should have at
least 8 characters" names a type, not a field, and appears verbatim on the
registration form otherwise. These specs pin down the translation.
"""

import pytest

from app.api.validation_messages import humanise, label_for


class TestLabelFor:
    @pytest.mark.parametrize(
        ("field", "expected"),
        [
            ("full_name", "Full name"),
            ("email", "Email"),
            ("ticket_price", "Ticket price"),
            ("seats_available", "Seats available"),
            ("event_code", "Event code"),
            ("", "This field"),
        ],
    )
    def test_turns_a_field_name_into_a_readable_label(self, field, expected):
        assert label_for(field) == expected


class TestHumanise:
    def test_explains_a_too_short_string_in_terms_of_the_field(self):
        issue = humanise(
            {
                "type": "string_too_short",
                "loc": ("body", "password"),
                "msg": "String should have at least 8 characters",
                "ctx": {"min_length": 8},
            }
        )

        assert issue == {
            "field": "password",
            "message": "Password must be at least 8 characters long.",
        }

    def test_explains_a_too_long_string(self):
        issue = humanise(
            {
                "type": "string_too_long",
                "loc": ("body", "event_code"),
                "msg": "String should have at most 32 characters",
                "ctx": {"max_length": 32},
            }
        )

        assert issue["message"] == "Event code must be at most 32 characters long."

    def test_explains_a_missing_field(self):
        issue = humanise({"type": "missing", "loc": ("body", "venue"), "msg": "Field required"})

        assert issue == {"field": "venue", "message": "Venue is required."}

    def test_explains_a_number_that_is_too_small(self):
        issue = humanise(
            {
                "type": "greater_than_equal",
                "loc": ("body", "tickets"),
                "msg": "Input should be greater than or equal to 1",
                "ctx": {"ge": 1},
            }
        )

        assert issue["message"] == "Tickets must be at least 1."

    def test_explains_a_value_that_is_not_a_number(self):
        issue = humanise(
            {
                "type": "int_parsing",
                "loc": ("body", "seats_available"),
                "msg": "Input should be a valid integer",
            }
        )

        assert issue["message"] == "Seats available must be a whole number."

    def test_explains_a_value_outside_a_fixed_set(self):
        issue = humanise(
            {
                "type": "literal_error",
                "loc": ("body", "category"),
                "msg": "Input should be 'concert', 'conference', 'sports' or 'theatre'",
                "ctx": {"expected": "'concert', 'conference', 'sports' or 'theatre'"},
            }
        )

        assert issue["message"] == (
            "Category must be one of: 'concert', 'conference', 'sports' or 'theatre'."
        )

    def test_explains_a_field_the_api_does_not_accept(self):
        issue = humanise(
            {"type": "extra_forbidden", "loc": ("body", "role"), "msg": "Extra inputs are not permitted"}
        )

        assert issue["message"] == "Role is not a field this endpoint accepts."

    def test_names_a_query_parameter_rather_than_the_body(self):
        issue = humanise(
            {"type": "missing", "loc": ("query", "name"), "msg": "Field required"}
        )

        assert issue["field"] == "name"

    def test_falls_back_to_pydantics_sentence_when_the_type_is_unknown(self):
        issue = humanise(
            {"type": "some_future_rule", "loc": ("body", "venue"), "msg": "is wrong somehow"}
        )

        assert issue["message"] == "Venue: is wrong somehow."

    def test_handles_an_error_with_no_field_at_all(self):
        issue = humanise({"type": "missing", "loc": ("body",), "msg": "Field required"})

        assert issue["field"] == "body"
        assert issue["message"].endswith(".")
