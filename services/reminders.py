"""Appointment reminders. A lightweight polling job (runs every minute) sends a
reminder once an appointment falls inside the lead window, then marks it sent —
so it survives restarts without persisting scheduler state.
"""
from __future__ import annotations

import datetime as dt
import logging
from zoneinfo import ZoneInfo

from aiogram import Bot

from core.config import get_settings
from db import repository as repo

logger = logging.getLogger(__name__)
settings = get_settings()


async def send_due_reminders(bot: Bot) -> None:
    now = dt.datetime.now(ZoneInfo(settings.timezone)).replace(tzinfo=None)
    for booking in await repo.due_reminders(now, settings.reminder_hours_before):
        service = await repo.get_service(booking.service_id)
        name = service.name if service else "запись"
        try:
            await bot.send_message(
                booking.client_tg_id,
                f"⏰ Напоминание: <b>{name}</b> сегодня в "
                f"{booking.start_time.strftime('%H:%M')}. Ждём вас!",
            )
            await repo.mark_reminded(booking.id)
        except Exception as exc:  # noqa: BLE001 — one bad send shouldn't stop the batch
            logger.warning("reminder send failed for booking %s: %s", booking.id, exc)
