"""Time handling.

Every timestamp in this system is stored as an ISO 8601 string in UTC with a
trailing ``Z`` and no sub-second part, for example ``2027-03-01T13:00:00Z``.

One canonical format buys two things:

* Times submitted from any client timezone compare correctly, because they are
  all converted to UTC on the way in.
* The format is fixed width, so SQLite can order and filter the column with a
  plain string comparison - no date functions, no surprises.

Functions that depend on "now" accept it as an argument. That keeps the
business rules (such as "an event that has started cannot be booked")
deterministic under test instead of depending on the wall clock.
"""

import re
from datetime import datetime, timezone

from app.domain.errors import ValidationError

#: The single stored representation.
ISO_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

_ISO_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?(Z|[+-]\d{2}:\d{2})$"
)


def now_utc() -> datetime:
    """The current moment, as a timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def to_iso(moment: datetime, field: str = "timestamp") -> str:
    """Render an aware datetime in the canonical stored format.

    Raises:
        ValidationError: if the value is not a timezone-aware datetime. A
            naive datetime is ambiguous, and guessing its zone would be a bug
            that only shows up for users in another country.
    """
    if not isinstance(moment, datetime):
        raise ValidationError(f"{field} must be a datetime.", details={"field": field})

    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValidationError(
            f"{field} must include a timezone.", details={"field": field}
        )

    return moment.astimezone(timezone.utc).replace(microsecond=0).strftime(ISO_FORMAT)


def parse_iso(text: str, field: str = "timestamp") -> datetime:
    """Parse an ISO 8601 timestamp into an aware UTC datetime.

    The offset is required: a timestamp with no zone cannot be placed on the
    timeline. Sub-second precision is accepted on input but discarded, so that
    a parsed value always round-trips through :func:`to_iso` unchanged.

    Raises:
        ValidationError: if the value is not a real, fully qualified timestamp.
    """
    if not isinstance(text, str) or not _ISO_PATTERN.match(text.strip()):
        raise ValidationError(
            f"{field} must be an ISO 8601 timestamp with a timezone, "
            "for example 2027-03-01T18:30:00+05:30.",
            details={"field": field},
        )

    candidate = text.strip()
    # datetime.fromisoformat only learned to read a trailing "Z" in Python
    # 3.11; normalising here keeps the module working on 3.10 as well.
    if candidate.endswith("Z"):
        candidate = f"{candidate[:-1]}+00:00"

    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError as exc:
        # Catches impossible dates such as month 13 or 30 February.
        raise ValidationError(
            f"{field} is not a real date and time.", details={"field": field}
        ) from exc

    return parsed.astimezone(timezone.utc).replace(microsecond=0)


def is_past(timestamp: str, now: datetime | None = None) -> bool:
    """Has ``timestamp`` already arrived?

    A moment that is exactly ``now`` counts as past: an event starting this
    second has started, so it can no longer be booked or cancelled.
    """
    reference = now if now is not None else now_utc()

    return parse_iso(timestamp) <= reference
