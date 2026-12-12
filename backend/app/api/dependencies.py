"""Shared FastAPI dependencies.

Wiring lives here so the route modules stay thin. Each request gets its own
SQLite connection, opened and closed by a dependency that uses ``yield`` -
the body runs before the endpoint, the code after ``yield`` runs once the
response has been produced, even if the endpoint raised.
"""

import sqlite3
from typing import Annotated, Iterator

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings
from app.database import connect, initialise_schema
from app.domain.errors import UnauthorizedError
from app.domain.models import User
from app.repositories.booking_repository import BookingRepository
from app.repositories.event_repository import EventRepository
from app.repositories.user_repository import UserRepository
from app.security.tokens import verify_token
from app.services.auth_service import AuthService
from app.services.booking_service import BookingService
from app.services.event_service import EventService

#: ``auto_error=False`` so a missing header reaches our own handler and comes
#: back in the same error shape as everything else, rather than FastAPI's.
_bearer_scheme = HTTPBearer(auto_error=False, description="JWT access token")

SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_connection(settings: SettingsDep) -> Iterator[sqlite3.Connection]:
    """Open a connection for the lifetime of one request."""
    connection = connect(settings.database_path)
    initialise_schema(connection)
    try:
        yield connection
    finally:
        connection.close()


ConnectionDep = Annotated[sqlite3.Connection, Depends(get_connection)]


def get_user_repository(connection: ConnectionDep) -> UserRepository:
    return UserRepository(connection)


def get_event_repository(connection: ConnectionDep) -> EventRepository:
    return EventRepository(connection)


def get_booking_repository(connection: ConnectionDep) -> BookingRepository:
    return BookingRepository(connection)


UserRepositoryDep = Annotated[UserRepository, Depends(get_user_repository)]
EventRepositoryDep = Annotated[EventRepository, Depends(get_event_repository)]
BookingRepositoryDep = Annotated[BookingRepository, Depends(get_booking_repository)]


def get_auth_service(users: UserRepositoryDep, settings: SettingsDep) -> AuthService:
    return AuthService(
        users,
        jwt_secret=settings.jwt_secret,
        token_ttl_seconds=settings.jwt_ttl_seconds,
    )


def get_event_service(
    events: EventRepositoryDep, bookings: BookingRepositoryDep
) -> EventService:
    return EventService(events, bookings=bookings)


def get_booking_service(
    connection: ConnectionDep,
    events: EventRepositoryDep,
    bookings: BookingRepositoryDep,
) -> BookingService:
    return BookingService(connection, events=events, bookings=bookings)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
EventServiceDep = Annotated[EventService, Depends(get_event_service)]
BookingServiceDep = Annotated[BookingService, Depends(get_booking_service)]


def get_current_user(
    users: UserRepositoryDep,
    settings: SettingsDep,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)
    ] = None,
) -> User:
    """Resolve the caller from the ``Authorization: Bearer <token>`` header.

    Raises:
        UnauthorizedError: if the header is missing, the token does not
            verify, or the user it names no longer exists.
    """
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError(
            "An access token is required.", code="MISSING_TOKEN"
        )

    claims = verify_token(credentials.credentials, settings.jwt_secret)
    user = users.find_by_id(claims.subject)

    if user is None:
        # The token is valid but the account has since been removed.
        raise UnauthorizedError(
            "This account no longer exists.", code="UNKNOWN_ACCOUNT"
        )

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
