"""Availability logic on top of the pure slot rules and the database."""
from __future__ import annotations

import datetime as dt

from core.config import get_settings
from db import repository as repo
from db.models import Service
from services.slots import free_slots

settings = get_settings()


async def bookable_days(today: dt.date) -> list[dt.date]:
    """Upcoming days (starting today) that have open working hours."""
    days: list[dt.date] = []
    for offset in range(settings.booking_days_ahead):
        day = today + dt.timedelta(days=offset)
        wh = await repo.get_working_hours(day.weekday())
        if wh and wh.is_open:
            days.append(day)
    return days


async def available_slots(day: dt.date, service: Service, now: dt.datetime) -> list[dt.time]:
    """Free start times for ``service`` on ``day``, respecting hours, existing
    bookings and (for today) the minimum lead time."""
    wh = await repo.get_working_hours(day.weekday())
    if wh is None or not wh.is_open:
        return []

    not_before = None
    if day == now.date():
        lead = (now + dt.timedelta(minutes=settings.min_lead_minutes)).time()
        not_before = lead

    booked = [(b.start_time, b.duration_min) for b in await repo.bookings_on(day)]
    return free_slots(
        opens_at=wh.opens_at,
        closes_at=wh.closes_at,
        duration_min=service.duration_min,
        step_min=settings.slot_step_minutes,
        booked=booked,
        not_before=not_before,
    )
