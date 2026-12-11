"""Application entry point.

Builds the FastAPI application: routers, CORS for the React development
server, and the exception handlers that give every failure one consistent
JSON shape.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import auth, bookings, events
from app.config import get_settings
from app.database import connect, initialise_schema
from app.domain.errors import AppError

logger = logging.getLogger("event_ticket_booking")

DESCRIPTION = """
A RESTful API for browsing events, booking tickets and managing a catalogue.

**Authentication.** Register or sign in, then send the returned token as
`Authorization: Bearer <token>`. Every endpoint except register and login
requires one.

**Money.** Prices cross this API in rupees. They are stored internally as
integer paise so totals stay exact.

**Errors.** Every failure returns `{"error": {"code", "message", "details"}}`.
Branch on `code`, not on the message text.
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Make sure the database file and schema exist before serving traffic."""
    settings = get_settings()

    connection = connect(settings.database_path)
    try:
        initialise_schema(connection)
    finally:
        connection.close()

    if settings.is_using_default_secret:
        logger.warning(
            "JWT_SECRET is still the development default. Set a long random "
            "value before running this anywhere other than your own machine."
        )

    yield


def create_app() -> FastAPI:
    """Build the application. A factory keeps tests free to build their own."""
    settings = get_settings()

    app = FastAPI(
        title="Event Ticket Booking System",
        description=DESCRIPTION,
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(events.router)
    app.include_router(bookings.router)

    _register_error_handlers(app)

    @app.get("/api/health", tags=["Health"], summary="Liveness check")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        """Send anyone who opens the bare host to the API documentation.

        The API itself lives under /api; landing on a 404 at the root is a
        poor first impression for someone exploring the service.
        """
        return RedirectResponse(url="/docs")

    return app


def _register_error_handlers(app: FastAPI) -> None:
    """Translate every kind of failure into the same JSON envelope."""

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        # Deliberate, expected failures: the error already knows its status
        # and its machine-readable code.
        return JSONResponse(status_code=exc.status_code, content=exc.to_dict())

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Pydantic rejected the request shape. Reshape its report into the
        # same {field, message} form the service layer produces.
        details = [
            {
                "field": ".".join(str(part) for part in error["loc"][1:]) or "body",
                "message": error["msg"],
            }
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Request validation failed.",
                    "details": details,
                }
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        _: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        # Framework-level failures such as 404 on an unknown path.
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": f"HTTP_{exc.status_code}",
                    "message": str(exc.detail),
                }
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        # Anything unforeseen: log the detail, tell the client nothing that
        # could help an attacker.
        logger.exception("Unhandled error while serving a request", exc_info=exc)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "Something went wrong on our side.",
                }
            },
        )


app = create_app()
