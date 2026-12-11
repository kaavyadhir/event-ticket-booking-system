"""Specs for the user repository.

The repository is the only place that knows SQL for users. It hands the rest
of the application domain objects, and turns database-level failures into
domain errors.
"""

import pytest

from app.domain.errors import ConflictError
from app.domain.models import User, UserRole
from app.repositories.user_repository import UserRepository


@pytest.fixture()
def users(db) -> UserRepository:
    return UserRepository(db)


class TestCreate:
    def test_returns_the_stored_user_with_an_id(self, users):
        user = users.create(
            email="kaavya@example.com",
            password_hash="scrypt$16384$8$1$c2FsdA==$a2V5",
            full_name="Kaavya Dhir",
            role=UserRole.USER,
        )

        assert isinstance(user, User)
        assert user.id > 0
        assert user.email == "kaavya@example.com"
        assert user.full_name == "Kaavya Dhir"
        assert user.role is UserRole.USER
        assert user.created_at.endswith("Z")

    def test_can_create_an_admin(self, users):
        admin = users.create(
            email="admin@example.com",
            password_hash="scrypt$x",
            full_name="Admin",
            role=UserRole.ADMIN,
        )

        assert admin.role is UserRole.ADMIN

    def test_rejects_an_email_that_is_already_registered(self, users):
        users.create(
            email="kaavya@example.com",
            password_hash="scrypt$x",
            full_name="Kaavya",
            role=UserRole.USER,
        )

        with pytest.raises(ConflictError) as caught:
            users.create(
                email="kaavya@example.com",
                password_hash="scrypt$y",
                full_name="Someone Else",
                role=UserRole.USER,
            )

        assert caught.value.code == "EMAIL_ALREADY_REGISTERED"

    def test_treats_a_differently_cased_email_as_the_same_account(self, users):
        users.create(
            email="kaavya@example.com",
            password_hash="scrypt$x",
            full_name="Kaavya",
            role=UserRole.USER,
        )

        with pytest.raises(ConflictError):
            users.create(
                email="KAAVYA@example.com",
                password_hash="scrypt$y",
                full_name="Kaavya",
                role=UserRole.USER,
            )


class TestFindByEmail:
    def test_finds_a_registered_user(self, users):
        created = users.create(
            email="kaavya@example.com",
            password_hash="scrypt$x",
            full_name="Kaavya",
            role=UserRole.USER,
        )

        assert users.find_by_email("kaavya@example.com") == created

    def test_matches_regardless_of_case(self, users):
        created = users.create(
            email="kaavya@example.com",
            password_hash="scrypt$x",
            full_name="Kaavya",
            role=UserRole.USER,
        )

        assert users.find_by_email("Kaavya@Example.COM") == created

    def test_returns_none_when_there_is_no_such_user(self, users):
        # None rather than an exception: "no account with this email" is an
        # ordinary outcome of a login attempt, not an error.
        assert users.find_by_email("nobody@example.com") is None


class TestFindById:
    def test_finds_a_user_by_id(self, users):
        created = users.create(
            email="kaavya@example.com",
            password_hash="scrypt$x",
            full_name="Kaavya",
            role=UserRole.USER,
        )

        assert users.find_by_id(created.id) == created

    def test_returns_none_for_an_unknown_id(self, users):
        assert users.find_by_id(9_999) is None
