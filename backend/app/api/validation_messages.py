"""Turning Pydantic's validation errors into sentences people can read.

Pydantic writes for developers. "String should have at least 8 characters"
names a type rather than the field the reader is looking at, and shown
verbatim under a password box it reads like a leaked stack trace.

This module is a pure function over Pydantic's error dictionaries, so it is
tested directly without an HTTP client.
"""

from typing import Any

#: Fields whose readable label is not simply the snake_case name tidied up.
_LABEL_OVERRIDES = {
    "email": "Email",
    "id": "ID",
}


def label_for(field: str) -> str:
    """Turn a field name into something to start a sentence with.

    ``full_name`` becomes ``Full name``; an empty name becomes a neutral
    stand-in so the sentence still reads.
    """
    if not field:
        return "This field"

    if field in _LABEL_OVERRIDES:
        return _LABEL_OVERRIDES[field]

    return field.replace("_", " ").capitalize()


def _field_name(error: dict[str, Any]) -> str:
    """The field a Pydantic error points at.

    ``loc`` is a path like ``("body", "password")`` or
    ``("query", "min_price")``; the first element names the request part, so
    the field is whatever follows it. When nothing follows, the request part
    itself is the most specific thing available.
    """
    location = [str(part) for part in error.get("loc", ())]

    if len(location) > 1:
        return ".".join(location[1:])

    return location[0] if location else ""


def humanise(error: dict[str, Any]) -> dict[str, str]:
    """Render one Pydantic error as ``{"field", "message"}``."""
    field = _field_name(error)
    label = label_for(field)
    context = error.get("ctx") or {}
    kind = error.get("type", "")

    if kind == "string_too_short":
        message = f"{label} must be at least {context.get('min_length')} characters long."
    elif kind == "string_too_long":
        message = f"{label} must be at most {context.get('max_length')} characters long."
    elif kind == "missing":
        message = f"{label} is required."
    elif kind in {"greater_than_equal", "greater_than"}:
        bound = context.get("ge", context.get("gt"))
        message = f"{label} must be at least {bound}."
    elif kind in {"less_than_equal", "less_than"}:
        bound = context.get("le", context.get("lt"))
        message = f"{label} must be at most {bound}."
    elif kind in {"int_parsing", "int_type"}:
        message = f"{label} must be a whole number."
    elif kind in {"float_parsing", "float_type", "decimal_parsing"}:
        message = f"{label} must be a number."
    elif kind in {"string_type", "string_pattern_mismatch"}:
        message = f"{label} is not in the expected format."
    elif kind in {"literal_error", "enum"}:
        expected = context.get("expected", "one of the allowed values")
        message = f"{label} must be one of: {expected}."
    elif kind == "extra_forbidden":
        message = f"{label} is not a field this endpoint accepts."
    elif kind in {"json_invalid", "model_type"}:
        message = "The request body must be a JSON object."
    else:
        # An unfamiliar rule: keep Pydantic's own sentence, but at least say
        # which field it is about.
        message = f"{label}: {error.get('msg', 'is not valid')}."

    return {"field": field, "message": message}


def summarise(issues: list[dict[str, str]]) -> str:
    """A one-line summary to sit above the field-level messages."""
    if len(issues) == 1:
        return issues[0]["message"]

    return "Please check the highlighted fields."
