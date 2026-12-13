"""Seed the database with accounts, a catalogue of events and one booking.

Run from the ``backend`` folder::

    python -m scripts.seed

Dates are computed **relative to today**, not hardcoded. A fixture file full
of fixed dates quietly rots: run it a year later and every event is in the
past, the dashboard is empty, and the first impression is of a broken app.

Registration through the API always creates an ordinary user, so this script
is the only way an administrator account comes into existence. That is
deliberate: an API that lets callers choose their own role is an API that
lets anyone become an admin.

Running it twice is safe - existing accounts, event codes and bookings are
left alone.
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Allow running this file directly as well as with -m.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings  # noqa: E402
from app.database import connect, initialise_schema, transaction  # noqa: E402
from app.domain.clock import to_iso  # noqa: E402
from app.domain.models import EventCategory, UserRole  # noqa: E402
from app.domain.money import multiply_paise  # noqa: E402
from app.repositories.booking_repository import BookingRepository  # noqa: E402
from app.repositories.event_repository import EventRepository  # noqa: E402
from app.repositories.user_repository import UserRepository  # noqa: E402
from app.security.password import hash_password  # noqa: E402

#: Events are described in Indian Standard Time, because that is how whoever
#: runs this thinks about them. They are stored in UTC.
IST = timezone(timedelta(hours=5, minutes=30))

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


def at(days_from_now: int, hour: int, minute: int = 0) -> str:
    """A start time, N days from today, at a given time of day in IST."""
    moment = (datetime.now(IST) + timedelta(days=days_from_now)).replace(
        hour=hour, minute=minute, second=0, microsecond=0
    )
    return to_iso(moment)


def catalogue() -> list[dict]:
    """The sample events, spread across categories, prices and dates."""
    return [
        {
            "event_code": "STANDUP-01",
            "name": "Standup Night: Open Mic Finals",
            "venue": "Canvas Laugh Club, Mumbai",
            "category": EventCategory.THEATRE,
            "starts_at": at(3, 21, 0),
            "ticket_price_paise": 59_900,
            "seats_available": 45,
        },
        {
            "event_code": "MIDSUMMER-01",
            "name": "A Midsummer Night's Dream",
            "venue": "Prithvi Theatre, Mumbai",
            "category": EventCategory.THEATRE,
            "starts_at": at(5, 19, 30),
            "ticket_price_paise": 79_900,
            "seats_available": 120,
        },
        {
            "event_code": "ROCK-LIVE",
            "name": "Midnight Echoes Live",
            "venue": "Phoenix Arena, Pune",
            "category": EventCategory.CONCERT,
            "starts_at": at(7, 19, 30),
            "ticket_price_paise": 149_900,
            "seats_available": 250,
        },
        {
            "event_code": "JAZZ-BRUNCH",
            "name": "Sunday Jazz Brunch",
            "venue": "Blue Frog, Mumbai",
            "category": EventCategory.CONCERT,
            "starts_at": at(9, 12, 0),
            "ticket_price_paise": 0,
            "seats_available": 60,
        },
        {
            "event_code": "QAWWALI-01",
            "name": "Qawwali Under the Stars",
            "venue": "Humayun's Tomb Lawns, Delhi",
            "category": EventCategory.CONCERT,
            "starts_at": at(12, 18, 30),
            "ticket_price_paise": 120_000,
            "seats_available": 180,
        },
        {
            "event_code": "DEV-SUMMIT",
            "name": "India Dev Summit",
            "venue": "Convention Centre, Bengaluru",
            "category": EventCategory.CONFERENCE,
            "starts_at": at(16, 10, 0),
            "ticket_price_paise": 499_900,
            "seats_available": 500,
        },
        {
            "event_code": "KABADDI-01",
            "name": "Pro Kabaddi Derby",
            "venue": "Thyagaraj Stadium, Delhi",
            "category": EventCategory.SPORTS,
            "starts_at": at(19, 20, 0),
            "ticket_price_paise": 64_900,
            "seats_available": 300,
        },
        {
            "event_code": "T20-FINAL",
            "name": "T20 Final",
            "venue": "Chinnaswamy Stadium, Bengaluru",
            "category": EventCategory.SPORTS,
            "starts_at": at(23, 19, 30),
            "ticket_price_paise": 89_900,
            "seats_available": 120,
        },
        {
            "event_code": "DESIGN-DAY",
            "name": "Design Systems Day",
            "venue": "WeWork Galaxy, Gurugram",
            "category": EventCategory.CONFERENCE,
            "starts_at": at(27, 9, 30),
            "ticket_price_paise": 249_900,
            "seats_available": 90,
        },
        {
            "event_code": "INDIE-NIGHT",
            "name": "Indie Night",
            "venue": "Hard Rock Cafe, Hyderabad",
            "category": EventCategory.CONCERT,
            "starts_at": at(31, 20, 0),
            "ticket_price_paise": 99_900,
            # Deliberately sold out, so the disabled Book button is visible.
            "seats_available": 0,
        },
        {
            "event_code": "CLASSICAL-01",
            "name": "Hindustani Classical Evening",
            "venue": "Chowdiah Memorial Hall, Bengaluru",
            "category": EventCategory.THEATRE,
            "starts_at": at(40, 18, 0),
            "ticket_price_paise": 45_000,
            "seats_available": 200,
        },
        {
            "event_code": "MARATHON-01",
            "name": "City Half Marathon",
            "venue": "Marine Drive, Mumbai",
            "category": EventCategory.SPORTS,
            "starts_at": at(48, 5, 30),
            "ticket_price_paise": 125_000,
            "seats_available": 1_000,
        },
        {
            "event_code": "WINTER-SHOWCASE",
            "name": "Winter Showcase (last month)",
            "venue": "India Habitat Centre, Delhi",
            "category": EventCategory.THEATRE,
            # In the past on purpose: it must not appear on the dashboard,
            # and it shows how the admin view differs from the public one.
            "starts_at": at(-14, 19, 0),
            "ticket_price_paise": 35_000,
            "seats_available": 80,
        },
    ]


def main() -> int:
    settings = get_settings()
    connection = connect(settings.database_path)

    try:
        initialise_schema(connection)
        users = UserRepository(connection)
        events = EventRepository(connection)
        bookings = BookingRepository(connection)

        print("Accounts")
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
            print(f"  + {role.value.lower():5}  {account['email']} / {account['password']}")

        print("\nEvents")
        for event in catalogue():
            if events.find_by_code(event["event_code"]):
                print(f"  = {event['event_code']} already exists")
                continue
            created = events.create(**event)
            print(f"  + {created.event_code:16} {created.name}")

        print("\nSample booking")
        _seed_booking(users, events, bookings, connection)

    finally:
        connection.close()

    print(f"\nDatabase ready at {settings.database_path}")
    print("Sign in as admin@example.com / Admin@12345 to manage events.")
    return 0


def _seed_booking(users, events, bookings, connection) -> None:
    """Give the demo user one confirmed booking.

    Without it the My Bookings page is empty on a fresh install, and every
    event reads "all seats left", which makes the capacity display look
    inert.
    """
    user = users.find_by_email(DEMO_USER["email"])
    event = events.find_by_code("ROCK-LIVE")

    if user is None or event is None:
        print("  = skipped (demo user or event missing)")
        return

    if bookings.list_for_user(user.id):
        print("  = demo user already has a booking")
        return

    tickets = 3
    with transaction(connection):
        if not events.reserve_seats(event.id, tickets):
            print("  = skipped (not enough seats)")
            return
        bookings.create(
            user_id=user.id,
            event_id=event.id,
            tickets=tickets,
            total_price_paise=multiply_paise(event.ticket_price_paise, tickets),
        )

    print(f"  + {DEMO_USER['email']} booked {tickets} tickets for {event.name}")


if __name__ == "__main__":
    raise SystemExit(main())
