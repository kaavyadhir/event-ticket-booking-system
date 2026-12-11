"""Registration and login.

The service owns the rules around credentials; it knows nothing about HTTP
and nothing about SQL. Its collaborator - the user repository - is injected,
so the rules can be tested directly and the storage could be swapped without
touching this file.
"""

import re
from dataclasses import dataclass

from app.domain.errors import UnauthorizedError, ValidationError
from app.domain.models import User, UserRole
from app.repositories.user_repository import UserRepository
from app.security.password import hash_password, verify_password
from app.security.tokens import sign_token

#: Short enough not to annoy, long enough to matter. Length does more for
#: password strength than symbol requirements do.
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 256
MAX_NAME_LENGTH = 120

#: Deliberately simple: one @, no whitespace, a dotted domain. Full RFC 5322
#: matching is famously unhelpful in practice.
_EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")

#: Verified when no account matches, so that a login attempt against an
#: unknown email costs the same time as one against a real account. Without
#: it, response time alone reveals which addresses are registered.
_DUMMY_HASH = hash_password("timing-equalisation-placeholder")

_SAME_CREDENTIALS_MESSAGE = "Email or password is incorrect."


@dataclass(frozen=True)
class AuthResult:
    """A signed-in user and the token that proves it."""

    user: User
    token: str
    expires_in_seconds: int


class AuthService:
    """Registers users and checks their credentials."""

    def __init__(
        self,
        users: UserRepository,
        *,
        jwt_secret: str,
        token_ttl_seconds: int = 86_400,
    ) -> None:
        self._users = users
        self._jwt_secret = jwt_secret
        self._token_ttl_seconds = token_ttl_seconds

    def register(
        self,
        *,
        email: str,
        password: str,
        full_name: str,
        role: UserRole = UserRole.USER,
    ) -> AuthResult:
        """Create an account and sign the new user in.

        Raises:
            ValidationError: if the email, name or password is unacceptable.
            ConflictError: if the email is already registered.
        """
        normalised_email = self._require_acceptable_email(email)
        normalised_name = self._require_acceptable_name(full_name)
        self._require_acceptable_password(password)

        user = self._users.create(
            email=normalised_email,
            password_hash=hash_password(password),
            full_name=normalised_name,
            role=role,
        )

        return self._issue(user)

    def login(self, *, email: str, password: str) -> AuthResult:
        """Check credentials and sign the user in.

        Raises:
            UnauthorizedError: if the email is unknown or the password is
                wrong. Both cases give an identical response, so this endpoint
                cannot be used to discover which addresses have accounts.
        """
        normalised = email.strip().lower() if isinstance(email, str) else ""
        user = self._users.find_by_email(normalised) if normalised else None

        if user is None:
            # Spend the same time as a real verification before failing.
            verify_password(password if isinstance(password, str) else "", _DUMMY_HASH)
            raise UnauthorizedError(_SAME_CREDENTIALS_MESSAGE, code="INVALID_CREDENTIALS")

        if not verify_password(password, user.password_hash):
            raise UnauthorizedError(_SAME_CREDENTIALS_MESSAGE, code="INVALID_CREDENTIALS")

        return self._issue(user)

    # ---------------------------------------------------------------- helpers

    def _issue(self, user: User) -> AuthResult:
        token = sign_token(
            subject=user.id,
            role=user.role.value,
            secret=self._jwt_secret,
            ttl_seconds=self._token_ttl_seconds,
        )
        return AuthResult(
            user=user, token=token, expires_in_seconds=self._token_ttl_seconds
        )

    @staticmethod
    def _require_acceptable_email(email: str) -> str:
        """Normalise an email address, or explain why it is unusable.

        Pydantic already checks the request body at the API edge. Re-checking
        here keeps the service safe to call from anywhere else - the seed
        script, a future CLI, the tests - rather than relying on a caller it
        cannot see.
        """
        if not isinstance(email, str):
            raise ValidationError("email must be text.", details={"field": "email"})

        normalised = email.strip().lower()

        if not normalised:
            raise ValidationError("email is required.", details={"field": "email"})
        if len(normalised) > 254 or not _EMAIL_PATTERN.match(normalised):
            raise ValidationError(
                "email must be a valid email address.", details={"field": "email"}
            )

        return normalised

    @staticmethod
    def _require_acceptable_name(full_name: str) -> str:
        if not isinstance(full_name, str):
            raise ValidationError(
                "full_name must be text.", details={"field": "full_name"}
            )

        normalised = full_name.strip()

        if not normalised:
            raise ValidationError(
                "full_name is required.", details={"field": "full_name"}
            )
        if len(normalised) > MAX_NAME_LENGTH:
            raise ValidationError(
                f"full_name must be at most {MAX_NAME_LENGTH} characters long.",
                details={"field": "full_name"},
            )

        return normalised

    @staticmethod
    def _require_acceptable_password(password: str) -> None:
        if not isinstance(password, str):
            raise ValidationError(
                "password must be text.", details={"field": "password"}
            )
        if len(password) < MIN_PASSWORD_LENGTH:
            raise ValidationError(
                f"password must be at least {MIN_PASSWORD_LENGTH} characters long.",
                details={"field": "password"},
            )
        if len(password) > MAX_PASSWORD_LENGTH:
            raise ValidationError(
                f"password must be at most {MAX_PASSWORD_LENGTH} characters long.",
                details={"field": "password"},
            )
