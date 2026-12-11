"""Data access for users.

This is the only module that writes SQL for the ``users`` table. It takes
rows in and gives :class:`~app.domain.models.User` objects back, so nothing
above it needs to know that the store is SQLite.
"""

import sqlite3

from app.domain.clock import now_utc, to_iso
from app.domain.errors import ConflictError
from app.domain.models import User, UserRole

_COLUMNS = "id, email, password_hash, full_name, role, created_at"


def _to_user(row: sqlite3.Row) -> User:
    return User(
        id=row["id"],
        email=row["email"],
        password_hash=row["password_hash"],
        full_name=row["full_name"],
        role=UserRole(row["role"]),
        created_at=row["created_at"],
    )


class UserRepository:
    """Reads and writes user records."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def create(
        self,
        *,
        email: str,
        password_hash: str,
        full_name: str,
        role: UserRole = UserRole.USER,
    ) -> User:
        """Insert a new user.

        Raises:
            ConflictError: if the email is already registered. The uniqueness
                rule is enforced by the database, so this cannot be lost to a
                race between two simultaneous registrations.
        """
        created_at = to_iso(now_utc())

        try:
            cursor = self._connection.execute(
                "INSERT INTO users (email, password_hash, full_name, role, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (email, password_hash, full_name, UserRole(role).value, created_at),
            )
        except sqlite3.IntegrityError as exc:
            raise ConflictError(
                "An account with this email address already exists.",
                code="EMAIL_ALREADY_REGISTERED",
                details={"field": "email"},
            ) from exc

        created = self.find_by_id(int(cursor.lastrowid))
        assert created is not None  # just inserted
        return created

    def find_by_email(self, email: str) -> User | None:
        """Look a user up by email, case-insensitively.

        Returns ``None`` rather than raising: "no account with this email" is
        an ordinary outcome of a login attempt.
        """
        row = self._connection.execute(
            f"SELECT {_COLUMNS} FROM users WHERE email = ? COLLATE NOCASE",
            (email,),
        ).fetchone()

        return _to_user(row) if row else None

    def find_by_id(self, user_id: int) -> User | None:
        """Look a user up by id, or ``None`` if there is no such user."""
        row = self._connection.execute(
            f"SELECT {_COLUMNS} FROM users WHERE id = ?", (user_id,)
        ).fetchone()

        return _to_user(row) if row else None
