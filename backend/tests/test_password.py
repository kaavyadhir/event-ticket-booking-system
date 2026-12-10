"""Specs for password storage.

Passwords are never stored, only verified. These specs pin down what the
stored value must look like and how it must behave when it is wrong, absent
or corrupt.
"""

import pytest

from app.domain.errors import ValidationError
from app.security.password import hash_password, verify_password


class TestHashPassword:
    def test_never_stores_the_plain_text(self):
        secret = "correct horse battery staple"

        assert secret not in hash_password(secret)

    def test_produces_a_different_hash_each_time(self):
        # A random salt per password means two users with the same password
        # get different stored values.
        assert hash_password("Password@123") != hash_password("Password@123")

    def test_records_the_algorithm_and_its_cost_parameters(self):
        parts = hash_password("Password@123").split("$")

        assert len(parts) == 6
        assert parts[0] == "scrypt"

    @pytest.mark.parametrize("bad", ["", None, 12345, b"bytes"])
    def test_refuses_anything_that_is_not_a_non_empty_string(self, bad):
        with pytest.raises(ValidationError):
            hash_password(bad)


class TestVerifyPassword:
    def test_accepts_the_correct_password(self):
        stored = hash_password("Password@123")

        assert verify_password("Password@123", stored) is True

    @pytest.mark.parametrize("wrong", ["Password@124", "password@123", "", "Password@123 "])
    def test_rejects_a_wrong_password(self, wrong):
        stored = hash_password("Password@123")

        assert verify_password(wrong, stored) is False

    @pytest.mark.parametrize(
        "corrupt",
        ["", "not-a-real-hash", "scrypt$1$2$3$4", "bcrypt$16384$8$1$c2FsdA==$a2V5", "scrypt$x$8$1$c2FsdA==$a2V5"],
    )
    def test_returns_false_for_a_corrupt_stored_hash_instead_of_raising(self, corrupt):
        # One bad database row must cost a single login attempt, not the
        # whole endpoint.
        assert verify_password("Password@123", corrupt) is False

    def test_handles_long_and_unicode_passwords(self):
        secret = "a" * 200 + "-पासवर्ड-🎟️"
        stored = hash_password(secret)

        assert verify_password(secret, stored) is True
        assert verify_password(secret + "x", stored) is False