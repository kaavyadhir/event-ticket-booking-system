"""End-to-end specs for the HTTP API.

These drive the real application through FastAPI's TestClient: routing,
dependency wiring, authentication, status codes and the error envelope. The
business rules themselves are covered in the service specs; what is checked
here is that they are correctly exposed over HTTP.
"""

import os

import pytest

# The rest of the suite has no third-party dependencies at all. Skip this
# module rather than fail if the web framework is not installed.
pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database import connect, initialise_schema  # noqa: E402
from app.domain.models import UserRole  # noqa: E402
from app.main import create_app  # noqa: E402
from app.repositories.user_repository import UserRepository  # noqa: E402
from app.security.password import hash_password  # noqa: E402

FUTURE_EVENT = {
    "event_code": "ROCK-01",
    "name": "Rock Night",
    "venue": "Phoenix Arena, Pune",
    "category": "concert",
    "starts_at": "2030-03-01T18:30:00+05:30",
    "ticket_price": 1499.55,
    "seats_available": 10,
}


@pytest.fixture()
def client(tmp_path, monkeypatch) -> TestClient:
    """A client talking to the real app, backed by a throwaway database."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "api.db"))
    monkeypatch.setenv("JWT_SECRET", "test-secret-value-which-is-long-enough")
    monkeypatch.setenv("JWT_TTL_SECONDS", "3600")
    get_settings.cache_clear()

    with TestClient(create_app()) as test_client:
        yield test_client

    get_settings.cache_clear()


@pytest.fixture()
def admin_token(client) -> str:
    """An administrator, created the way the seed script does."""
    settings = get_settings()
    connection = connect(settings.database_path)
    try:
        initialise_schema(connection)
        UserRepository(connection).create(
            email="admin@example.com",
            password_hash=hash_password("Admin@12345"),
            full_name="Admin",
            role=UserRole.ADMIN,
        )
    finally:
        connection.close()

    response = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Admin@12345"},
    )
    return response.json()["access_token"]


@pytest.fixture()
def user_token(client) -> str:
    response = client.post(
        "/api/auth/register",
        json={
            "email": "kaavya@example.com",
            "password": "Password@123",
            "full_name": "Kaavya Dhir",
        },
    )
    return response.json()["access_token"]


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def create_event(client, admin_token, **overrides) -> dict:
    response = client.post(
        "/api/events", json={**FUTURE_EVENT, **overrides}, headers=auth(admin_token)
    )
    assert response.status_code == 201, response.text
    return response.json()


class TestHealth:
    def test_reports_ok(self, client):
        assert client.get("/api/health").json() == {"status": "ok"}


class TestRegistration:
    def test_creates_an_account_and_returns_a_token(self, client):
        response = client.post(
            "/api/auth/register",
            json={
                "email": "kaavya@example.com",
                "password": "Password@123",
                "full_name": "Kaavya Dhir",
            },
        )

        assert response.status_code == 201
        body = response.json()
        assert body["user"]["email"] == "kaavya@example.com"
        assert body["user"]["role"] == "USER"
        assert body["token_type"] == "bearer"
        assert body["access_token"]

    def test_never_returns_the_password(self, client):
        response = client.post(
            "/api/auth/register",
            json={
                "email": "kaavya@example.com",
                "password": "Password@123",
                "full_name": "Kaavya",
            },
        )

        assert "Password@123" not in response.text
        assert "password" not in response.json()["user"]

    def test_rejects_a_duplicate_email_with_409(self, client, user_token):
        response = client.post(
            "/api/auth/register",
            json={
                "email": "kaavya@example.com",
                "password": "Password@456",
                "full_name": "Someone",
            },
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"

    def test_rejects_a_short_password_with_422(self, client):
        response = client.post(
            "/api/auth/register",
            json={"email": "a@example.com", "password": "short", "full_name": "A"},
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    def test_explains_a_short_password_in_plain_english(self, client):
        # Pydantic's own wording is "String should have at least 8
        # characters", which is not something to show a person signing up.
        response = client.post(
            "/api/auth/register",
            json={"email": "a@example.com", "password": "short", "full_name": "A"},
        )
        body = response.json()["error"]

        assert body["message"] == "Password must be at least 8 characters long."
        assert body["details"] == [
            {"field": "password", "message": "Password must be at least 8 characters long."}
        ]

    def test_summarises_when_several_fields_are_wrong(self, client):
        response = client.post(
            "/api/auth/register", json={"password": "short"}
        )
        body = response.json()["error"]

        assert body["message"] == "Please check the highlighted fields."
        assert {issue["field"] for issue in body["details"]} == {
            "email",
            "full_name",
            "password",
        }

    def test_cannot_make_yourself_an_admin(self, client):
        # "role" is not part of the request model, so it is rejected outright
        # rather than quietly ignored.
        response = client.post(
            "/api/auth/register",
            json={
                "email": "sneaky@example.com",
                "password": "Password@123",
                "full_name": "Sneaky",
                "role": "ADMIN",
            },
        )

        assert response.status_code == 422


class TestLogin:
    def test_returns_a_token_for_correct_credentials(self, client, user_token):
        response = client.post(
            "/api/auth/login",
            json={"email": "kaavya@example.com", "password": "Password@123"},
        )

        assert response.status_code == 200
        assert response.json()["access_token"]

    def test_me_returns_the_signed_in_user(self, client, user_token):
        response = client.get("/api/auth/me", headers=auth(user_token))

        assert response.status_code == 200
        assert response.json()["email"] == "kaavya@example.com"
        assert "password" not in response.json()

    def test_me_requires_a_token(self, client):
        assert client.get("/api/auth/me").status_code == 401

    def test_rejects_bad_credentials_with_401(self, client, user_token):
        response = client.post(
            "/api/auth/login",
            json={"email": "kaavya@example.com", "password": "wrong-password"},
        )

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"


class TestProtectedRoutes:
    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("get", "/api/events"),
            ("get", "/api/events/search"),
            ("post", "/api/events"),
            ("get", "/api/bookings/me"),
        ],
    )
    def test_require_a_token(self, client, method, path):
        response = getattr(client, method)(path)

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "MISSING_TOKEN"

    def test_reject_a_tampered_token(self, client, user_token):
        response = client.get("/api/events", headers=auth(user_token + "x"))

        assert response.status_code == 401
        assert response.json()["error"]["code"] == "INVALID_TOKEN"


class TestEventManagement:
    def test_an_admin_can_create_an_event(self, client, admin_token):
        created = create_event(client, admin_token)

        assert created["event_code"] == "ROCK-01"
        assert created["ticket_price"] == 1499.55
        assert created["starts_at"] == "2030-03-01T13:00:00Z"
        assert created["is_sold_out"] is False
        assert created["has_started"] is False

    def test_a_customer_cannot_create_an_event(self, client, user_token):
        response = client.post(
            "/api/events", json=FUTURE_EVENT, headers=auth(user_token)
        )

        assert response.status_code == 403
        assert response.json()["error"]["code"] == "ADMIN_ONLY"

    def test_a_duplicate_event_code_is_rejected(self, client, admin_token):
        create_event(client, admin_token)

        response = client.post(
            "/api/events", json=FUTURE_EVENT, headers=auth(admin_token)
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "EVENT_CODE_ALREADY_EXISTS"

    def test_an_admin_can_update_an_event(self, client, admin_token):
        created = create_event(client, admin_token)

        response = client.put(
            f"/api/events/{created['id']}",
            json={"name": "Rock Night 2030"},
            headers=auth(admin_token),
        )

        assert response.status_code == 200
        assert response.json()["name"] == "Rock Night 2030"
        assert response.json()["venue"] == created["venue"]

    def test_refuses_to_delete_an_event_with_confirmed_bookings(
        self, client, admin_token, user_token
    ):
        event = create_event(client, admin_token)
        client.post(
            f"/api/events/{event['id']}/book",
            json={"tickets": 1},
            headers=auth(user_token),
        )

        response = client.delete(f"/api/events/{event['id']}", headers=auth(admin_token))

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "EVENT_HAS_BOOKINGS"
        assert client.get(
            f"/api/events/{event['id']}", headers=auth(admin_token)
        ).status_code == 200

    def test_reports_capacity_alongside_availability(self, client, admin_token, user_token):
        event = create_event(client, admin_token, seats_available=10)
        client.post(
            f"/api/events/{event['id']}/book",
            json={"tickets": 3},
            headers=auth(user_token),
        )

        body = client.get(f"/api/events/{event['id']}", headers=auth(admin_token)).json()

        assert body["total_seats"] == 10
        assert body["seats_available"] == 7
        assert body["seats_booked"] == 3

    def test_refuses_a_capacity_below_what_is_booked(
        self, client, admin_token, user_token
    ):
        event = create_event(client, admin_token, seats_available=10)
        client.post(
            f"/api/events/{event['id']}/book",
            json={"tickets": 6},
            headers=auth(user_token),
        )

        response = client.put(
            f"/api/events/{event['id']}",
            json={"total_seats": 4},
            headers=auth(admin_token),
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "CAPACITY_BELOW_BOOKINGS"

    def test_an_admin_can_delete_an_event(self, client, admin_token):
        created = create_event(client, admin_token)

        assert client.delete(
            f"/api/events/{created['id']}", headers=auth(admin_token)
        ).status_code == 204
        assert client.get(
            f"/api/events/{created['id']}", headers=auth(admin_token)
        ).status_code == 404

    def test_an_admin_can_add_seats(self, client, admin_token):
        created = create_event(client, admin_token, seats_available=5)

        response = client.post(
            f"/api/events/{created['id']}/add-seats",
            json={"seats": 45},
            headers=auth(admin_token),
        )

        assert response.json()["seats_available"] == 50

    def test_a_customer_cannot_add_seats(self, client, admin_token, user_token):
        created = create_event(client, admin_token)

        response = client.post(
            f"/api/events/{created['id']}/add-seats",
            json={"seats": 10},
            headers=auth(user_token),
        )

        assert response.status_code == 403


class TestListingAndSearch:
    def test_lists_upcoming_events(self, client, admin_token, user_token):
        create_event(client, admin_token)

        response = client.get("/api/events", headers=auth(user_token))

        assert response.status_code == 200
        assert [event["event_code"] for event in response.json()] == ["ROCK-01"]

    def test_search_matches_part_of_the_name(self, client, admin_token, user_token):
        create_event(client, admin_token)
        create_event(client, admin_token, event_code="TECH-01", name="Tech Summit")

        response = client.get(
            "/api/events/search", params={"name": "rock"}, headers=auth(user_token)
        )

        assert [event["event_code"] for event in response.json()] == ["ROCK-01"]

    def test_search_filters_by_category_and_price(
        self, client, admin_token, user_token
    ):
        create_event(client, admin_token, ticket_price=1499.55)
        create_event(
            client,
            admin_token,
            event_code="TECH-01",
            name="Tech Summit",
            category="conference",
            ticket_price=4999.00,
        )

        response = client.get(
            "/api/events/search",
            params={"category": "conference", "min_price": 2000},
            headers=auth(user_token),
        )

        assert [event["event_code"] for event in response.json()] == ["TECH-01"]

    def test_search_route_is_not_mistaken_for_an_event_id(self, client, user_token):
        # Regression guard: "/search" must be matched before "/{event_id}".
        response = client.get("/api/events/search", headers=auth(user_token))

        assert response.status_code == 200
        assert isinstance(response.json(), list)


class TestBookingOverHttp:
    def test_books_tickets_and_reduces_availability(
        self, client, admin_token, user_token
    ):
        event = create_event(client, admin_token, seats_available=10)

        response = client.post(
            f"/api/events/{event['id']}/book",
            json={"tickets": 3},
            headers=auth(user_token),
        )

        assert response.status_code == 201
        booking = response.json()
        assert booking["tickets"] == 3
        assert booking["total_price"] == 4498.65
        assert booking["status"] == "CONFIRMED"
        assert booking["event"]["seats_available"] == 7

    def test_rejects_more_tickets_than_seats_with_409(
        self, client, admin_token, user_token
    ):
        event = create_event(client, admin_token, seats_available=2)

        response = client.post(
            f"/api/events/{event['id']}/book",
            json={"tickets": 3},
            headers=auth(user_token),
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "INSUFFICIENT_SEATS"

    @pytest.mark.parametrize("tickets", [0, -1, 1.5, "two"])
    def test_rejects_an_invalid_ticket_count_with_422(
        self, client, admin_token, user_token, tickets
    ):
        event = create_event(client, admin_token)

        response = client.post(
            f"/api/events/{event['id']}/book",
            json={"tickets": tickets},
            headers=auth(user_token),
        )

        assert response.status_code == 422

    def test_rejects_booking_an_unknown_event_with_404(self, client, user_token):
        response = client.post(
            "/api/events/9999/book", json={"tickets": 1}, headers=auth(user_token)
        )

        assert response.status_code == 404

    def test_lists_my_bookings(self, client, admin_token, user_token):
        event = create_event(client, admin_token)
        client.post(
            f"/api/events/{event['id']}/book",
            json={"tickets": 2},
            headers=auth(user_token),
        )

        response = client.get("/api/bookings/me", headers=auth(user_token))

        assert response.status_code == 200
        bookings = response.json()
        assert len(bookings) == 1
        assert bookings[0]["event"]["event_code"] == "ROCK-01"
        assert bookings[0]["can_cancel"] is True


class TestCancellationOverHttp:
    def test_cancels_and_returns_the_seats(self, client, admin_token, user_token):
        event = create_event(client, admin_token, seats_available=10)
        booking = client.post(
            f"/api/events/{event['id']}/book",
            json={"tickets": 4},
            headers=auth(user_token),
        ).json()

        response = client.post(
            f"/api/bookings/{booking['id']}/cancel", headers=auth(user_token)
        )

        assert response.status_code == 200
        assert response.json()["status"] == "CANCELLED"
        assert response.json()["can_cancel"] is False

        remaining = client.get(
            f"/api/events/{event['id']}", headers=auth(user_token)
        ).json()
        assert remaining["seats_available"] == 10

    def test_cannot_cancel_twice(self, client, admin_token, user_token):
        event = create_event(client, admin_token)
        booking = client.post(
            f"/api/events/{event['id']}/book",
            json={"tickets": 1},
            headers=auth(user_token),
        ).json()
        client.post(f"/api/bookings/{booking['id']}/cancel", headers=auth(user_token))

        response = client.post(
            f"/api/bookings/{booking['id']}/cancel", headers=auth(user_token)
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "BOOKING_ALREADY_CANCELLED"

    def test_another_user_cannot_cancel_my_booking(self, client, admin_token, user_token):
        event = create_event(client, admin_token)
        booking = client.post(
            f"/api/events/{event['id']}/book",
            json={"tickets": 1},
            headers=auth(user_token),
        ).json()

        intruder = client.post(
            "/api/auth/register",
            json={
                "email": "rhea@example.com",
                "password": "Password@123",
                "full_name": "Rhea",
            },
        ).json()["access_token"]

        response = client.post(
            f"/api/bookings/{booking['id']}/cancel", headers=auth(intruder)
        )

        assert response.status_code == 403
        assert response.json()["error"]["code"] == "NOT_YOUR_BOOKING"


class TestErrorEnvelope:
    def test_unknown_paths_use_the_same_shape(self, client):
        body = client.get("/api/nope").json()

        assert "error" in body
        assert body["error"]["code"] == "HTTP_404"

class TestRoot:
    def test_the_bare_host_redirects_to_the_documentation(self, client):
        response = client.get("/", follow_redirects=False)

        assert response.status_code in (302, 307)
        assert response.headers["location"] == "/docs"
