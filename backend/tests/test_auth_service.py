"""Specs for the authentication service."""

import pytest

from app.domain.errors import ConflictError, UnauthorizedError, ValidationError
from app.domain.models import UserRole
from app.repositories.user_repository import UserRepository
from app.security.tokens import verify_token
from app.services.auth_service import AuthService

SECRET = "test-secret-value-which-is-long-enough"


@pytest.fixture()
def auth(db) -> AuthService:
    return AuthService(UserRepository(db), jwt_secret=SECRET, token_ttl_seconds=3600)


class TestRegister:
    def test_creates_an_account_and_returns_a_usable_token(self, auth):
        result = auth.register(
            email="kaavya@example.com", password="Password@123", full_name="Kaavya Dhir"
        )

        assert result.user.email == "kaavya@example.com"
        assert result.user.role is UserRole.USER
        assert verify_token(result.token, SECRET).subject == result.user.id

    def test_never_keeps_the_plain_password(self, auth, db):
        auth.register(
            email="kaavya@example.com", password="Password@123", full_name="Kaavya"
        )

        stored = db.execute("SELECT password_hash FROM users").fetchone()[0]
        assert "Password@123" not in stored
        assert stored.startswith("scrypt$")

    def test_normalises_the_email(self, auth):
        result = auth.register(
            email="  Kaavya@Example.COM ", password="Password@123", full_name="Kaavya"
        )

        assert result.user.email == "kaavya@example.com"

    def test_rejects_an_email_that_is_already_registered(self, auth):
        auth.register(email="kaavya@example.com", password="Password@123", full_name="K")

        with pytest.raises(ConflictError):
            auth.register(
                email="KAAVYA@example.com", password="Password@456", full_name="K"
            )

    @pytest.mark.parametrize("weak", ["", "short", "1234567"])
    def test_rejects_a_password_that_is_too_short(self, auth, weak):
        with pytest.raises(ValidationError):
            auth.register(email="kaavya@example.com", password=weak, full_name="Kaavya")

    @pytest.mark.parametrize("bad", ["", "   ", "not-an-email", "a@b"])
    def test_rejects_an_invalid_email(self, auth, bad):
        with pytest.raises(ValidationError):
            auth.register(email=bad, password="Password@123", full_name="Kaavya")

    def test_rejects_a_blank_name(self, auth):
        with pytest.raises(ValidationError):
            auth.register(
                email="kaavya@example.com", password="Password@123", full_name="   "
            )

    def test_can_create_an_administrator(self, auth):
        result = auth.register(
            email="admin@example.com",
            password="Password@123",
            full_name="Admin",
            role=UserRole.ADMIN,
        )

        assert result.user.role is UserRole.ADMIN
        assert verify_token(result.token, SECRET).role == "ADMIN"


class TestLogin:
    def test_returns_a_token_for_correct_credentials(self, auth):
        registered = auth.register(
            email="kaavya@example.com", password="Password@123", full_name="Kaavya"
        )

        result = auth.login(email="kaavya@example.com", password="Password@123")

        assert result.user.id == registered.user.id
        assert verify_token(result.token, SECRET).subject == registered.user.id

    def test_accepts_the_email_in_any_case(self, auth):
        auth.register(
            email="kaavya@example.com", password="Password@123", full_name="Kaavya"
        )

        assert auth.login(email="KAAVYA@Example.com", password="Password@123") is not None

    def test_rejects_a_wrong_password(self, auth):
        auth.register(
            email="kaavya@example.com", password="Password@123", full_name="Kaavya"
        )

        with pytest.raises(UnauthorizedError):
            auth.login(email="kaavya@example.com", password="Password@124")

    def test_rejects_an_unknown_email(self, auth):
        with pytest.raises(UnauthorizedError):
            auth.login(email="nobody@example.com", password="Password@123")

    def test_gives_the_same_message_whether_the_email_or_password_is_wrong(self, auth):
        # Distinguishing the two would let anyone test which email addresses
        # have accounts here.
        auth.register(
            email="kaavya@example.com", password="Password@123", full_name="Kaavya"
        )

        with pytest.raises(UnauthorizedError) as wrong_password:
            auth.login(email="kaavya@example.com", password="nope-wrong-one")
        with pytest.raises(UnauthorizedError) as unknown_email:
            auth.login(email="nobody@example.com", password="nope-wrong-one")

        assert wrong_password.value.message == unknown_email.value.message
        assert wrong_password.value.code == unknown_email.value.code
