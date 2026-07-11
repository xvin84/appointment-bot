# Appointment Bot - Telegram booking bot

**English** | [Русский](README.ru.md)

A Telegram bot that lets clients **book an appointment in a few taps** - pick a
service, a day and a free time slot - while the owner manages services and working
hours from an in-bot admin panel, gets notified on every booking, and the bot sends
clients a reminder before their visit.

Built for the small-business booking use case (salons, tutors, clinics, coaches) on
aiogram 3 with SQLite - no external services to run.

## Features

**For clients**
- `/start` → choose service → choose day → pick a free slot → leave name & phone → done.
- Only genuinely free slots are shown (respects working hours, service duration,
  existing bookings and a minimum lead time for today).
- A reminder arrives before the appointment.

**For the owner (admin)**
- `/admin` panel: add services (name, duration, price), set weekly working hours per
  weekday, view upcoming bookings and cancel them.
- Instant notification on every new booking; the client is notified on cancellation.

## Stack

Python 3.12 · aiogram 3 · SQLAlchemy 2.0 (async) + **SQLite** (aiosqlite) ·
APScheduler (reminders) · pydantic-settings · pytest.

## How booking works

The scheduling core is a small pure function, [`free_slots`](services/slots.py),
kept independent of the database and Telegram so the rules are easy to test:

> given the day's opening hours, the service duration, the slot step, the already
> booked intervals and an optional earliest start, return the start times a client
> can pick - excluding anything that overlaps an existing booking or falls in the past.

The database layer feeds it real working hours and bookings ([`services/booking.py`](services/booking.py)),
and `create_booking` re-checks for overlap inside the transaction, with a
`(date, start_time)` unique constraint as the final guard against a double-booking race.

## Run locally

```bash
cp .env.example .env          # set BOT_TOKEN and ADMIN_IDS
uv sync
uv run python main.py
```

On first start the bot seeds one demo service and Mon-Fri 10:00-19:00 hours, so it's
bookable immediately. Set `ADMIN_IDS` to your Telegram id (via `@userinfobot`) and
use `/admin` to add your real services and hours. SQLite means there's nothing else
to install - deploy is a single process on any cheap VPS.

## Tests

```bash
uv run pytest        # slot-logic unit tests, no bot token or database needed
```

## License

[MIT](LICENSE)
