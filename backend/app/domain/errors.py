"""Application error hierarchy.

Every error the application raises on purpose carries two extra pieces of
information: the HTTP status it should map to, and a stable machine-readable
``code``. A single exception handler in the API layer can therefore turn any
``AppError`` into a response without knowing anything about the domain, and
clients can branch on ``code`` instead of parsing English prose.
"""

from typing import Any


class AppError(Exception):
    """Base class for every deliberate application failure."""

    status_code: int = 500
    code: str = "INTERNAL_ERROR"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        details: Any = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details = details

    def to_dict(self) -> dict[str, Any]:
        """Render the error as the JSON body the API returns."""
        payload: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details is not None:
            payload["details"] = self.details
        return {"error": payload}


class ValidationError(AppError):
    """The request was understood but its contents are not acceptable."""

    status_code = 422
    code = "VALIDATION_ERROR"


class UnauthorizedError(AppError):
    """No valid credentials were supplied."""

    status_code = 401
    code = "UNAUTHORIZED"

    def __init__(self, message: str = "Authentication is required.", **kwargs: Any) -> None:
        super().__init__(message, **kwargs)


class ForbiddenError(AppError):
    """Credentials were valid, but this caller may not perform the action."""

    status_code = 403
    code = "FORBIDDEN"

    def __init__(
        self,
        message: str = "You are not allowed to perform this action.",
        **kwargs: Any,
    ) -> None:
        super().__init__(message, **kwargs)


class NotFoundError(AppError):
    """The addressed resource does not exist."""

    status_code = 404
    code = "NOT_FOUND"

    def __init__(self, message: str = "Resource not found.", **kwargs: Any) -> None:
        super().__init__(message, **kwargs)


class ConflictError(AppError):
    """The request conflicts with the current state of the system.

    This is the home of the kata's business rules: a duplicate event code,
    not enough seats left, an event that has already started, or a booking
    that was cancelled once already.
    """

    status_code = 409
    code = "CONFLICT"
