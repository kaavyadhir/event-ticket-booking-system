# Event Ticket Booking System

A full-stack event ticketing application, built test-first for the Incubyte TDD kata.

**Live demo — [https://showpass-kaavya.duckdns.org](https://showpass-kaavya.duckdns.org)** ·
sign in with `kaavya@example.com` / `Password@123`, or `admin@example.com` /
`Admin@12345` to manage the catalogue. The interactive API documentation is at
[/docs](https://showpass-kaavya.duckdns.org/docs).

> Running on an AWS EC2 instance behind nginx, with a Let's Encrypt certificate
> and an Elastic IP so the address survives a restart. The seeded accounts above
> are public on purpose — please do not register with a password you use
> elsewhere.

Browse upcoming events, search them by name, venue, category, date or price, book
tickets, and cancel before the event starts. Administrators manage the catalogue
and top up capacity.

- **Backend** — Python 3.11+ / FastAPI / SQLite, with a hand-rolled repository
  layer instead of an ORM.
- **Frontend** — React 18 + TypeScript + Tailwind CSS v4, built with Vite.
- **Tests** — pytest, written before the code they cover.

---

## Contents

- [What it does](#what-it-does)
- [Architecture](#architecture)
- [Running it locally](#running-it-locally)
- [Demo accounts](#demo-accounts)
- [API reference](#api-reference)
- [Business rules](#business-rules)
- [Testing](#testing)
- [Design decisions](#design-decisions)
- [Screenshots](#screenshots)
- [My AI Usage](#my-ai-usage)

---

## What it does

**For anyone with an account**

- Register and sign in; the API returns a JWT that the frontend stores and sends
  on every later request.
- See every upcoming event, soonest first.
- Search and filter by name, venue, category, date range and price range — all
  combinable.
- Book a chosen number of tickets. The Book button is disabled when an event is
  sold out or has already started.
- See every booking made, with the total paid, and cancel one before the event
  starts.

**For administrators**

- Create, update and delete events.
- Add seats to an existing event.
- See the whole catalogue, past events included.

---

## Architecture

```
┌──────────────────────────────────────────────┐
│  React SPA (Vite, TypeScript, Tailwind v4)   │
│  pages → components → lib/api.ts             │
└───────────────────┬──────────────────────────┘
                    │  JSON over HTTP, Bearer token
┌───────────────────▼──────────────────────────┐
│  FastAPI                                      │
│  app/api/routes   ── HTTP, status codes       │
│  app/schemas.py   ── Pydantic request shapes  │
├───────────────────────────────────────────────┤
│  app/services     ── BUSINESS RULES           │
│                      auth, events, bookings   │
├───────────────────────────────────────────────┤
│  app/repositories ── SQL, one per table       │
│  app/domain       ── entities, money, time    │
│  app/security     ── scrypt hashing, JWT      │
├───────────────────────────────────────────────┤
│  SQLite file (backend/data/app.db)            │
└───────────────────────────────────────────────┘
```

The layering is the point. Each layer only knows about the one below it:

- **Routes** translate HTTP into method calls. They contain no rules.
- **Services** own every business rule and know nothing about HTTP or SQL, which
  is why they can be tested directly — most of the suite lives here.
- **Repositories** are the only places that write SQL. They return domain
  objects, so nothing above them knows the store is SQLite.
- **Domain** holds the entities plus the two things that are easy to get wrong:
  money and time.

---

## Running it locally

You need **Python 3.11 or newer** and **Node.js 18 or newer**.

### 1. Backend

```bash
cd backend

python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements-dev.txt

# Create an admin, a demo user and some sample events
python -m scripts.seed

uvicorn app.main:app --reload --port 8000
```

The API is now on <http://127.0.0.1:8000>, with interactive documentation at
<http://127.0.0.1:8000/docs>.

Configuration is optional — copy `backend/.env.example` to `backend/.env` if you
want to change the database path, token lifetime or signing secret. Everything
has a working development default.

### 2. Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. Vite proxies `/api` to the backend on port 8000, so
there is nothing else to configure.

---

## Demo accounts

Created by `python -m scripts.seed`:

| Role  | Email                 | Password       |
| ----- | --------------------- | -------------- |
| Admin | `admin@example.com`   | `Admin@12345`  |
| User  | `kaavya@example.com`  | `Password@123` |

Registration through the API always creates an ordinary user. Administrators
exist only via the seed script — an API that lets callers pick their own role is
an API that lets anyone become an administrator.

---

## API reference

All paths are prefixed `/api`. Every endpoint except register and login needs an
`Authorization: Bearer <token>` header.

| Method   | Path                       | Who         | Purpose                               |
| -------- | -------------------------- | ----------- | ------------------------------------- |
| `POST`   | `/auth/register`           | Anyone      | Create an account, receive a token    |
| `POST`   | `/auth/login`              | Anyone      | Exchange credentials for a token      |
| `GET`    | `/auth/me`                 | Signed in   | Confirm who the token belongs to      |
| `GET`    | `/events`                  | Signed in   | List upcoming events                  |
| `GET`    | `/events/search`           | Signed in   | Filter by name/venue/category/date/price |
| `GET`    | `/events/{id}`             | Signed in   | One event                             |
| `POST`   | `/events`                  | Admin       | Create an event                       |
| `PUT`    | `/events/{id}`             | Admin       | Update an event                       |
| `DELETE` | `/events/{id}`             | Admin       | Delete an event                       |
| `POST`   | `/events/{id}/add-seats`   | Admin       | Increase capacity                     |
| `POST`   | `/events/{id}/book`        | Signed in   | Book `{ "tickets": 2 }`               |
| `GET`    | `/bookings/me`             | Signed in   | The caller's bookings                 |
| `POST`   | `/bookings/{id}/cancel`    | Owner only  | Cancel a booking                      |
| `GET`    | `/health`                  | Anyone      | Liveness check                        |

### Error shape

Every failure returns the same envelope, so clients branch on `code` rather than
parsing prose:

```json
{
  "error": {
    "code": "INSUFFICIENT_SEATS",
    "message": "Only 2 seat(s) are left for this event.",
    "details": { "seats_available": 2 }
  }
}
```

| Status | When                                                           |
| ------ | -------------------------------------------------------------- |
| `401`  | No token, a bad token, or wrong credentials                     |
| `403`  | Signed in but not allowed — not an admin, not your booking      |
| `404`  | No such event or booking                                        |
| `409`  | A business rule says no — duplicate code, no seats, already started, already cancelled |
| `422`  | The request itself is malformed                                 |

---

## Business rules

Each rule from the brief, and where it is enforced and tested:

| Rule | Enforced in | Tests |
| --- | --- | --- |
| Event codes are unique (create **and** update) | `EventRepository`, plus a `UNIQUE COLLATE NOCASE` column | `test_event_repository.py`, `test_event_service.py` |
| Tickets must be a whole number ≥ 1, ≤ seats available | `BookingService._ticket_count` and the seat check | `test_booking_service.py::TestTicketCountRule` |
| A rejected booking must not change seats available | the reserve happens only inside the transaction | `test_a_rejected_request_leaves_the_seat_count_untouched` |
| An event that has started cannot be booked | `BookingService.book` via `clock.is_past` | `test_booking_service.py::TestPastEventRule` |
| A booking records user, event, tickets, total, time, status | `BookingRepository.create` | `test_records_every_detail_the_brief_asks_for` |
| The total uses the price **at the time of booking** | total is computed then stored, never recomputed | `test_the_total_is_frozen_at_the_price_when_booked` |
| Only the booking's owner may cancel it | `BookingService._own_booking` | `test_only_the_user_who_booked_can_cancel` |
| Cancel only before the event starts | `BookingService.cancel` | `test_cannot_cancel_once_the_event_has_started` |
| Cancelling returns the tickets | `EventRepository.release_seats`, same transaction | `test_returns_the_tickets_to_the_pool` |
| A booking cannot be cancelled twice | status check inside the `UPDATE` | `test_a_booking_cannot_be_cancelled_twice` |

Two rules beyond the brief, added because the brief's wording leaves a hole:

| Rule | Why | Tests |
| --- | --- | --- |
| An event with confirmed bookings cannot be deleted | the schema cascades deletes to bookings, so one click would destroy tickets people hold | `test_refuses_to_delete_an_event_that_has_confirmed_bookings` |
| Capacity may never be set below the tickets already sold | otherwise an admin typo retrospectively oversells the event | `test_refuses_a_capacity_below_what_is_already_booked` |

---

## Testing

```bash
cd backend
pytest                 # the whole suite
pytest -v              # one line per test
pytest --cov=app       # with coverage
```

The suite is written test-first. The commit history shows the red-green-refactor
cycle: a `test(...)` commit adds failing specs, and the `feat(...)` commit that
follows makes them pass.

A generated run is saved at [`docs/TEST-REPORT.md`](docs/TEST-REPORT.md).

Tests are organised the same way the code is:

| File | Covers |
| --- | --- |
| `test_money.py` | rupee/paise conversion, floating-point traps |
| `test_password.py` | scrypt hashing, corrupt stored hashes |
| `test_clock.py` | ISO 8601 handling, "has it started" |
| `test_tokens.py` | JWT signing and the attacks it must refuse |
| `test_database.py` | schema constraints, transactions |
| `test_*_repository.py` | SQL, search, atomic seat movement |
| `test_auth_service.py` | registration and login rules |
| `test_event_service.py` | validation and admin-only rules |
| `test_booking_service.py` | every booking and cancellation rule |
| `test_api.py` | the endpoints end to end, through FastAPI |

---

## Design decisions

Things that were deliberate, and are worth asking about:

**Money is stored as integer paise, never a float.**
`19.99 * 100` is `1998.9999999999998` in IEEE-754 arithmetic. Totals computed
from rupee floats drift by a paisa, which is the sort of bug that shows up in a
reconciliation report six months later. Rupees exist only at the API boundary;
`app/domain/money.py` is the single crossing point.

**Seats are reserved with the check inside the `UPDATE`.**

```sql
UPDATE events SET seats_available = seats_available - ?
 WHERE id = ? AND seats_available >= ?
```

A read-then-write would let two simultaneous requests both see the last seat and
both book it. Because the condition is part of the statement, the second one
matches zero rows and is told there are not enough seats. The same trick guards
double cancellation, where the status is part of the `UPDATE`.

**Capacity and availability are separate columns.**
`total_seats` is how big the room is; `seats_available` is how much of it is
unsold. A single column cannot carry both, and more importantly it leaves
nothing to check a suspicious value against - an admin typing `seats_available:
10` into an event with 50 tickets sold would simply be believed. With both
columns there is an invariant, `seats_available == total_seats - booked`, which
the service enforces on every update and the schema backs with a CHECK
constraint. It also means the interface can say "7 of 10 left" rather than just
"7 left".

**Deleting an event with confirmed bookings is refused.**
`bookings.event_id` cascades on delete, so without a guard one admin click
destroys every ticket sold for that event, silently and irreversibly. The
service refuses with a 409 while any confirmed booking exists. Cancelled
bookings do not block it, because those tickets are already released. Deletion
still works for events nobody has booked, which is what the brief asks for.

**No ORM.**
Three tables and a handful of queries do not need SQLAlchemy, and the SQL in a
repository layer is easier to review than a chain of ORM calls. It also keeps the
runtime dependency list to FastAPI, Uvicorn and Pydantic.

**JWT is implemented directly on `hmac`.**
Only HS256 is supported and the algorithm is fixed by the module, never read from
the token header. That is what closes the two classic JWT holes: the `alg: none`
downgrade, and verifying an RS256 token as HS256. See `test_tokens.py`.

**Login gives the same answer for a wrong password and an unknown email.**
Otherwise the endpoint becomes a way to discover which addresses have accounts. A
dummy hash is verified on the unknown-email path so the timing matches too.

**Timestamps are ISO 8601 UTC strings with a trailing `Z`.**
One fixed-width format means SQLite can filter and order them with plain string
comparison, and a user in another timezone still gets the right answer.

**Services take their collaborators as constructor arguments.**
That is what makes the rules testable without a web server, and it is why most of
the suite needs neither HTTP nor mocks.

---

## Deploying

The application is two processes: Uvicorn serving the API, and a static build
of the frontend. The simplest arrangement puts nginx in front, serving the
build and proxying `/api` to Uvicorn - then `VITE_API_BASE_URL` stays unset
and the relative `/api` path works exactly as it does in development.

```bash
# backend
export ENVIRONMENT=production
export JWT_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export CORS_ORIGIN="https://your-domain"      # the browser origin, exactly
export DATABASE_PATH=/var/lib/showpass/app.db # outside the checkout

python -m scripts.seed                        # once, on first boot
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```bash
# frontend
npm ci && npm run build        # produces dist/, served by nginx
```

Things that will bite otherwise:

- **`ENVIRONMENT=production` is a safety catch, not decoration.** With it set,
  the app refuses to start on the default signing secret - which is published
  in this repository, so anyone could otherwise mint an administrator token.
- **`CORS_ORIGIN` must match the browser's origin exactly**, scheme included,
  or every request fails in the browser while working fine from curl.
- **Do not pass `--reload`,** and run a single worker: SQLite serialises
  writes, and more workers buy nothing here.

## Known limitations

Deliberate, and worth naming rather than discovering:

- **The seeded accounts are public.** The credentials are in this README and
  on the sign-in page. That is right for a demo and wrong for anything else;
  a real deployment would seed no accounts and create the first administrator
  out of band.
- **No rate limiting on sign-in.** The endpoint resists user enumeration and
  hashes with scrypt, but nothing slows down repeated attempts. In production
  this belongs at the edge - nginx or the load balancer - rather than in the
  application.
- **The access token is kept in `localStorage`,** which is readable by any
  script that gets onto the page. The alternative, an httpOnly cookie, trades
  that for CSRF handling and a more involved local setup. For a single-page
  app talking to its own API, this is the usual trade; it is a trade, not an
  oversight.
- **SQLite is a single-writer database.** Correct here, and the booking path
  is safe under concurrency, but a real ticketing system with simultaneous
  on-sale traffic would want PostgreSQL. The repository layer is the only
  thing that would change.

---

## Screenshots

### Browsing events

Cards carry the venue, start time with a countdown, price and remaining
capacity. A sold-out event shows its Book button disabled rather than hiding
it.

![The events dashboard](docs/screenshots/search_events.png)

### My bookings

Cancelled bookings stay as a record rather than disappearing, and the Cancel
button is absent when the server says the booking can no longer be cancelled.

![My bookings, showing a confirmed and a cancelled booking](docs/screenshots/bookings.png)

### Managing the catalogue

Administrators create, edit and delete events and top up capacity. The start
date cannot be set in the past.

![The admin event management screen](docs/screenshots/manage_admin.png)

---

## My AI Usage

**Tool used:** Claude (Opus 5), through the Claude desktop app. A single working
session, from the first commit to the last. The complete, unedited transcript is
in [`prompts/`](prompts/).

**How I used it.** Heavily, and across the whole build rather than in isolated
patches. In practice the loop was: I described what the brief required and the
constraints I wanted, Claude proposed a design and wrote the specs for one small
unit, we ran them and watched them fail, Claude wrote the implementation, we ran
them again, and I committed. That cycle repeated for money handling, password
hashing, time handling, JWT, the database schema, each repository, each service,
the HTTP layer and the React frontend.

Concretely, Claude:

- drafted the test cases for every module, including edge cases I would not have
  reached for on my own — the `alg: none` JWT downgrade, a corrupt password hash
  in the database, 30 February as a start date, two simultaneous bookings for the
  last seat;
- wrote most of the implementation code;
- proposed the layering (routes → services → repositories → domain) and the
  decision to store money as integer paise;
- wrote this README and the docstrings.

**What I did.** I chose the stack — I already work in FastAPI, and I wanted code
I could defend rather than code that merely passed. I ran the tests and made the
commits. I read the output at each red and green step rather than taking the
summary on trust, and I decided what to keep: where Claude's choices went beyond
the brief — at one point it added a 20-ticket-per-booking cap that appears
nowhere in the specification — that came out rather than staying in.

Every commit Claude contributed to carries the co-author trailer, and the chat
history in `prompts/` is complete and unedited.

**Reflection.** The honest summary is that AI did most of the typing and a good
share of the thinking, and that changed where my effort went rather than how much
there was. The valuable part was not generation speed; it was that writing tests
first with a tool that never gets bored produces a much harsher test suite than I
would write by hand at 1am. The edge cases above are real bugs that would have
shipped.

The risk is equally real: it is very easy to accumulate code you cannot explain.
I spent time after the build going back through each module until I could account
for every decision — why the seat check lives inside the `UPDATE`, why login
hashes a dummy password on the unknown-email path, why `Decimal(str(value))` and
not `Decimal(value)`. Code I cannot explain is a liability regardless of who typed
it, and reviewing it is not optional overhead. That is the part I would carry into
a real team: the tool raises the ceiling on what you can produce, and leaves the
floor — understanding what you shipped — exactly where it was.

---

## Project structure

```
event-ticket-booking-system/
├── backend/
│   ├── app/
│   │   ├── api/           routes and FastAPI dependencies
│   │   ├── domain/        entities, errors, money, time
│   │   ├── repositories/  one per table, all the SQL
│   │   ├── security/      scrypt hashing, JWT
│   │   ├── services/      the business rules
│   │   ├── config.py      settings from the environment
│   │   ├── database.py    connection, schema, transactions
│   │   ├── main.py        app factory and error handlers
│   │   └── schemas.py     Pydantic request/response models
│   ├── scripts/seed.py    admin, demo user, sample events
│   └── tests/             the suite
├── frontend/
│   └── src/
│       ├── components/    cards, modal, filters, navbar
│       ├── context/       authentication state
│       ├── lib/           API client, formatting
│       └── pages/         login, register, events, bookings, admin
├── docs/                  test report and screenshots
└── prompts/               unedited AI chat history
```
