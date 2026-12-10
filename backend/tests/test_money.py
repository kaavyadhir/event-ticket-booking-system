"""Specs for money handling.

Prices are stored as integer paise so that arithmetic on them is exact.
Binary floating point cannot represent most decimal fractions, so doing sums
on rupee floats eventually produces a total that is a paisa out.
"""

from decimal import Decimal

import pytest

from app.domain.errors import ValidationError
from app.domain.money import multiply_paise, paise_to_rupees, rupees_to_paise


class TestRupeesToPaise:
    def test_converts_a_whole_number_of_rupees(self):
        assert rupees_to_paise(500) == 50_000

    def test_converts_a_price_with_paise(self):
        assert rupees_to_paise(1499.55) == 149_955

    @pytest.mark.parametrize(
        ("rupees", "expected"),
        [(19.99, 1_999), (0.29, 29), (8.17, 817), (0.07, 7)],
    )
    def test_is_not_fooled_by_floating_point(self, rupees, expected):
        # 19.99 * 100 == 1998.9999999999998 in IEEE-754 arithmetic.
        assert rupees_to_paise(rupees) == expected

    def test_accepts_decimal_and_string_input(self):
        assert rupees_to_paise(Decimal("1499.55")) == 149_955
        assert rupees_to_paise("1499.55") == 149_955

    def test_accepts_zero(self):
        assert rupees_to_paise(0) == 0

    def test_rejects_a_negative_price(self):
        with pytest.raises(ValidationError):
            rupees_to_paise(-1)

    def test_rejects_more_than_two_decimal_places(self):
        with pytest.raises(ValidationError):
            rupees_to_paise(10.999)

    @pytest.mark.parametrize("bad", [float("nan"), float("inf"), None, "abc", [1]])
    def test_rejects_values_that_are_not_usable_numbers(self, bad):
        with pytest.raises(ValidationError):
            rupees_to_paise(bad)


class TestPaiseToRupees:
    def test_converts_paise_back_to_rupees(self):
        assert paise_to_rupees(149_955) == Decimal("1499.55")
        assert paise_to_rupees(50_000) == Decimal("500.00")
        assert paise_to_rupees(0) == Decimal("0.00")

    @pytest.mark.parametrize("rupees", ["0", "1", "19.99", "0.05", "1499.55", "99999.99"])
    def test_round_trips_exactly(self, rupees):
        assert paise_to_rupees(rupees_to_paise(rupees)) == Decimal(rupees).quantize(Decimal("0.01"))

    def test_rejects_a_non_integer_amount_of_paise(self):
        with pytest.raises(ValidationError):
            paise_to_rupees(10.5)


class TestMultiplyPaise:
    def test_multiplies_a_unit_price_by_a_quantity(self):
        assert multiply_paise(149_955, 3) == 449_865

    def test_returns_zero_for_a_quantity_of_zero(self):
        assert multiply_paise(149_955, 0) == 0

    @pytest.mark.parametrize(("paise", "quantity"), [(100, 1.5), (100, -1), (100, "2")])
    def test_rejects_an_invalid_quantity(self, paise, quantity):
        with pytest.raises(ValidationError):
            multiply_paise(paise, quantity)
