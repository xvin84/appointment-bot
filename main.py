"""Entry point: init DB, seed demo data, start the reminder scheduler, poll."""
from __future__ import annotations

import asyncio
import datetime as dt
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.types import BotCommand
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from bot.handlers.admin import admin_router
from bot.handlers.booking import booking_router
from bot.handlers.start import start_router
from core.config import get_settings
from db import repository as repo
from db.engine import init_db
from services.reminders import send_due_reminders

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)


async def seed_demo_data() -> None:
    """Create one service and Mon–Fri hours if the database is empty, so the bot
    is bookable out of the box for a demo. Real setup is done via /admin."""
    if await repo.list_active_services():
        return
    for weekday in range(7):
        if await repo.get_working_hours(weekday):
            return
    await repo.add_service("Консультация", 30, 0)
    for weekday in range(5):  # Mon–Fri
        await repo.set_working_hours(weekday, dt.time(10, 0), dt.time(19, 0), is_open=True)
    logger.info("Seeded demo service and Mon–Fri working hours.")


async def main() -> None:
    settings = get_settings()
    await init_db()
    await seed_demo_data()

    proxy = settings.bot_proxy or None
    session = AiohttpSession(proxy=proxy) if proxy else None
    if proxy:
        logger.info("Using proxy for Telegram API: %s", proxy)
    bot = Bot(
        token=settings.bot_token,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(admin_router)
    dp.include_router(start_router)
    dp.include_router(booking_router)

    scheduler = AsyncIOScheduler(timezone=settings.timezone)
    scheduler.add_job(send_due_reminders, "interval", minutes=1, args=[bot])
    scheduler.start()

    await bot.set_my_commands([
        BotCommand(command="start", description="Записаться"),
        BotCommand(command="admin", description="Панель администратора"),
    ])
    await bot.delete_webhook(drop_pending_updates=True)
    logger.info("Appointment bot started.")
    try:
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
