"""Seed the database with an administrator and a few sample events.

Run from the ``backend`` folder::

    python -m scripts.seed

Registration through the API always creates an ordinary user, so this script
is the only way an administrator account comes into existence. That is
deliberate: an API that lets callers choose their own role is an API that
lets anyone become an admin.

Running it twice is safe - existing accounts and event codes are left alone.
"""

import sys
from pathlib import Path

# Allow running this file directly as well as with -m.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings  # noqa: E402
from app.database import connect, initialise_schema  # noqa: E402
from app.domain.models import EventCategory, UserRole  # noqa: E402
from app.repositories.event_repository import EventRepository  # noqa: E402
from app.repositories.user_repository import UserRepository  # noqa: E402
from app.security.password import hash_password  # noqa: E402

ADMIN = {
    "email": "admin@example.com",
    "password": "Admin@12345",
    "full_name": "Platform Admin",
}

DEMO_USER = {
    "email": "kaavya@example.com",
    "password": "Password@123",
    "full_name": "Kaavya Dhir",
}

SAMPLE_EVENTS = [
    {
        "event_code": "ROCK-2030",
        "name": "Midnight Echoes Live",
        "venue": "Phoenix Arena, Pune",
        "category": EventCategory.CONCERT,
        "starts_at": "2030-03-01T13:00:00Z",
        "ticket_price_paise": 149_900,
        "seats_available": 250,
    },
    {
        "event_code": "TECH-2030",
        "name": "India Dev Summit",
        "venue": "Convention Centre, Bengaluru",
        "category": EventCategory.CONFERENCE,
        "starts_at": "2030-04-15T04:30:00Z",
        "ticket_price_paise": 499_900,
        "seats_available": 500,
    },
    {
        "event_code": "CRIC-2030",
        "name": "T20 Final",
        "venue": "Chinnaswamy Stadium, Bengaluru",
        "category": EventCategory.SPORTS,
        "starts_at": "2030-05-20T09:00:00Z",
        "ticket_price_paise": 89_900,
        "seats_available": 40,
    },
    {
        "event_code": "THEA-2030",
        "name": "A Midsummer Night's Dream",
        "venue": "Prithvi Theatre, Mumbai",
        "category": EventCategory.THEATRE,
        "starts_at": "2030-02-11T14:00:00Z",
        "ticket_price_paise": 79_900,
        "seats_available": 120,
    },
    {
        "event_code": "JAZZ-2030",
        "name": "Sunday Jazz Brunch",
        "venue": "Blue Frog, Mumbai",
        "category": EventCategory.CONCERT,
        "starts_at": "2030-01-19T06:30:00Z",
        "ticket_price_paise": 0,
        "seats_available": 60,
    },
    {
        "event_code": "SOLD-2030",
        "name": "Indie Night (Sold Out)",
        "venue": "Hard Rock Cafe, Hyderabad",
        "category": EventCategory.CONCERT,
        "starts_at": "2030-06-05T15:00:00Z",
        "ticket_price_paise": 99_900,
        "seats_available": 0,
    },
]


def main() -> int:
    settings = get_settings()
    connection = connect(settings.database_path)

    try:
        initialise_schema(connection)
        users = UserRepository(connection)
        events = EventRepository(connection)

        for account, role in ((ADMIN, UserRole.ADMIN), (DEMO_USER, UserRole.USER)):
            if users.find_by_email(account["email"]):
                print(f"  = {account['email']} already exists")
                continue
            users.create(
                email=account["email"],
                password_hash=hash_password(account["password"]),
                full_name=account["full_name"],
                role=role,
            )
            print(f"  + {role.value.lower()} {account['email']} / {account['password']}")

        for event in SAMPLE_EVENTS:
            if events.find_by_code(event["event_code"]):
                print(f"  = event {event['event_code']} already exists")
                continue
            events.create(**event)
            print(f"  + event {event['event_code']}  {event['name']}")

    finally:
        connection.close()

    print(f"\nDatabase ready at {settings.database_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
