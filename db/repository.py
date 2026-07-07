"""Database access. Each function manages its own async session — simple and
self-contained for a small single-specialist bot.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from db.engine import async_session
from db.models import Booking, Service, WorkingHour
from services.slots import _overlaps


# ── Services ──────────────────────────────────────────────────────────────────

async def list_active_services() -> list[Service]:
    async with async_session() as s:
        rows = await s.execute(select(Service).where(Service.is_active.is_(True)).order_by(Service.id))
        return list(rows.scalars().all())


async def get_service(service_id: int) -> Service | None:
    async with async_session() as s:
        return await s.get(Service, service_id)


async def add_service(name: str, duration_min: int, price: int) -> Service:
    async with async_session() as s:
        service = Service(name=name, duration_min=duration_min, price=price)
        s.add(service)
        await s.commit()
        await s.refresh(service)
        return service


async def deactivate_service(service_id: int) -> None:
    async with async_session() as s:
        service = await s.get(Service, service_id)
        if service:
            service.is_active = False
            await s.commit()


# ── Working hours ─────────────────────────────────────────────────────────────

async def get_working_hours(weekday: int) -> WorkingHour | None:
    async with async_session() as s:
        rows = await s.execute(select(WorkingHour).where(WorkingHour.weekday == weekday))
        return rows.scalar_one_or_none()


async def set_working_hours(weekday: int, opens_at: dt.time, closes_at: dt.time, is_open: bool = True) -> None:
    async with async_session() as s:
        rows = await s.execute(select(WorkingHour).where(WorkingHour.weekday == weekday))
        wh = rows.scalar_one_or_none()
        if wh is None:
            wh = WorkingHour(weekday=weekday, opens_at=opens_at, closes_at=closes_at, is_open=is_open)
            s.add(wh)
        else:
            wh.opens_at, wh.closes_at, wh.is_open = opens_at, closes_at, is_open
        await s.commit()


# ── Bookings ──────────────────────────────────────────────────────────────────

async def bookings_on(date: dt.date) -> list[Booking]:
    async with async_session() as s:
        rows = await s.execute(
            select(Booking).where(Booking.date == date, Booking.status == "booked")
        )
        return list(rows.scalars().all())


async def create_booking(
    *, service_id: int, client_tg_id: int, client_name: str, client_phone: str | None,
    date: dt.date, start_time: dt.time, duration_min: int,
) -> Booking | None:
    """Create a booking, or return ``None`` if the slot was taken meanwhile.

    Re-checks overlap inside the transaction (guards against a race between two
    clients), and the ``(date, start_time)`` unique constraint is the final backstop.
    """
    async with async_session() as s:
        rows = await s.execute(
            select(Booking).where(Booking.date == date, Booking.status == "booked")
        )
        for b in rows.scalars().all():
            if _overlaps(start_time, duration_min, b.start_time, b.duration_min):
                return None
        booking = Booking(
            service_id=service_id, client_tg_id=client_tg_id, client_name=client_name,
            client_phone=client_phone, date=date, start_time=start_time, duration_min=duration_min,
        )
        s.add(booking)
        try:
            await s.commit()
        except IntegrityError:
            await s.rollback()
            return None
        await s.refresh(booking)
        return booking


async def upcoming_bookings(from_dt: dt.datetime, limit: int = 50) -> list[Booking]:
    async with async_session() as s:
        rows = await s.execute(
            select(Booking)
            .where(Booking.status == "booked", Booking.date >= from_dt.date())
            .order_by(Booking.date, Booking.start_time)
            .limit(limit)
        )
        return list(rows.scalars().all())


async def cancel_booking(booking_id: int) -> Booking | None:
    async with async_session() as s:
        booking = await s.get(Booking, booking_id)
        if booking is None or booking.status != "booked":
            return None
        booking.status = "cancelled"
        await s.commit()
        await s.refresh(booking)
        return booking


async def due_reminders(now: dt.datetime, hours_before: int) -> list[Booking]:
    """Booked appointments whose start is within ``hours_before`` and not yet reminded."""
    async with async_session() as s:
        rows = await s.execute(
            select(Booking).where(Booking.status == "booked", Booking.reminded.is_(False))
        )
        due: list[Booking] = []
        for b in rows.scalars().all():
            start = dt.datetime.combine(b.date, b.start_time)
            if now <= start <= now + dt.timedelta(hours=hours_before):
                due.append(b)
        return due


async def mark_reminded(booking_id: int) -> None:
    async with async_session() as s:
        booking = await s.get(Booking, booking_id)
        if booking:
            booking.reminded = True
            await s.commit()
