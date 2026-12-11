"""Application configuration.

Settings come from environment variables with development-friendly defaults,
so the project runs straight after a clone with no .env file. The one value
that must be changed outside development is ``JWT_SECRET``; the application
says so loudly at startup if it is left at its default.
"""

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_JWT_SECRET = "dev-only-change-me-to-a-long-random-string"


@dataclass(frozen=True)
class Settings:
    """Everything the application needs to know about its environment."""

    database_path: Path
    jwt_secret: str
    jwt_ttl_seconds: int
    cors_origins: tuple[str, ...]

    @property
    def is_using_default_secret(self) -> bool:
        return self.jwt_secret == DEFAULT_JWT_SECRET


def _int_from_env(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        raise RuntimeError(f"{name} must be a whole number, got {raw!r}") from None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Read the settings once and reuse them."""
    database_path = Path(
        os.environ.get("DATABASE_PATH") or BACKEND_ROOT / "data" / "app.db"
    )

    origins = os.environ.get("CORS_ORIGIN") or "http://localhost:5173,http://127.0.0.1:5173"

    return Settings(
        database_path=database_path,
        jwt_secret=os.environ.get("JWT_SECRET") or DEFAULT_JWT_SECRET,
        jwt_ttl_seconds=_int_from_env("JWT_TTL_SECONDS", 86_400),
        cors_origins=tuple(origin.strip() for origin in origins.split(",") if origin.strip()),
    )
