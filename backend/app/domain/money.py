"""Money handling.

Prices are stored and multiplied as **paise** - integer minor units - because
binary floating point cannot represent most decimal fractions exactly.
``19.99 * 100`` evaluates to ``1998.9999999999998``, so arithmetic on rupee
floats would eventually produce a total that is a paisa out. Over a table of
bookings, that is a reconciliation bug nobody enjoys finding.

Rupees appear only at the edges of the system (the JSON API), and every
crossing goes through this module.
"""

from decimal import Decimal, DecimalException

from app.domain.errors import ValidationError

PAISE_PER_RUPEE = 100
MAX_DECIMAL_PLACES = 2
_RUPEE_QUANTUM = Decimal("0.01")

#: Anything that can sensibly be read as an amount of money.
Rupees = int | float | str | Decimal


def _to_decimal(value: Rupees, field: str) -> Decimal:
    """Convert an incoming amount to Decimal without inheriting float error.

    ``Decimal(0.07)`` keeps the binary approximation and yields
    ``0.070000000000000006938893903907228377647697925567626953125``, so the
    value is routed through ``str`` first: ``Decimal(str(0.07))`` is exactly
    ``0.07``.
    """
    # bool is a subclass of int; True is not a price.
    if isinstance(value, bool):
        raise ValidationError(f"{field} must be a number.", details={"field": field})

    try:
        amount = Decimal(str(value))
    except (DecimalException, ValueError, TypeError) as exc:
        raise ValidationError(
            f"{field} must be a number.", details={"field": field}
        ) from exc

    if not amount.is_finite():
        raise ValidationError(f"{field} must be a finite number.", details={"field": field})

    return amount


def rupees_to_paise(value: Rupees, field: str = "price") -> int:
    """Convert an amount in rupees into whole paise.

    Raises:
        ValidationError: if the amount is negative, not a finite number, or
            carries more precision than a paisa.
    """
    amount = _to_decimal(value, field)

    if amount < 0:
        raise ValidationError(f"{field} must not be negative.", details={"field": field})

    exponent = amount.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -MAX_DECIMAL_PLACES:
        raise ValidationError(
            f"{field} must have at most {MAX_DECIMAL_PLACES} decimal places.",
            details={"field": field},
        )

    # Exact: the value is known to have at most two decimal places, so
    # multiplying by 100 lands on a whole number.
    return int(amount * PAISE_PER_RUPEE)


def paise_to_rupees(paise: int, field: str = "price") -> Decimal:
    """Convert whole paise back into rupees, for presentation.

    Raises:
        ValidationError: if the amount is not a whole number of paise.
    """
    if isinstance(paise, bool) or not isinstance(paise, int):
        raise ValidationError(
            f"{field} must be a whole number of paise.", details={"field": field}
        )

    return (Decimal(paise) / PAISE_PER_RUPEE).quantize(_RUPEE_QUANTUM)


def multiply_paise(paise: int, quantity: int) -> int:
    """Multiply a unit price in paise by a whole quantity.

    Integer multiplication keeps the result exact, which is what makes a
    booking's stored ``total_price`` trustworthy years later.

    Raises:
        ValidationError: if either operand is not a non-negative whole number.
    """
    if isinstance(paise, bool) or not isinstance(paise, int) or paise < 0:
        raise ValidationError(
            "price must be a non-negative whole number of paise.",
            details={"field": "price"},
        )

    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 0:
        raise ValidationError(
            "quantity must be a non-negative whole number.",
            details={"field": "quantity"},
        )

    return paise * quantity
