"""In-bot admin panel: services, working hours, bookings. Restricted to ADMIN_IDS."""
from __future__ import annotations

import datetime as dt

from aiogram import F, Router
from aiogram.filters import Command, Filter
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    TelegramObject,
)

from bot.states import AddService, SetHours
from core.config import get_settings
from db import repository as repo

admin_router = Router()
settings = get_settings()

_WEEKDAYS_RU = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]


class IsAdmin(Filter):
    async def __call__(self, event: TelegramObject) -> bool:
        user = getattr(event, "from_user", None)
        return bool(user and settings.is_admin(user.id))


admin_router.message.filter(IsAdmin())
admin_router.callback_query.filter(IsAdmin())


def _menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Услуга", callback_data="adm:add")],
        [InlineKeyboardButton(text="🕒 Часы работы", callback_data="adm:hours")],
        [InlineKeyboardButton(text="📋 Записи", callback_data="adm:list")],
    ])


@admin_router.message(Command("admin"))
async def admin_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Панель администратора:", reply_markup=_menu())


# ── Add service ───────────────────────────────────────────────────────────────

@admin_router.callback_query(F.data == "adm:add")
async def add_start(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddService.name)
    await call.message.answer("Название услуги:")
    await call.answer()


@admin_router.message(AddService.name, F.text)
async def add_name(message: Message, state: FSMContext) -> None:
    await state.update_data(name=message.text.strip())
    await state.set_state(AddService.duration)
    await message.answer("Длительность в минутах (число):")


@admin_router.message(AddService.duration, F.text)
async def add_duration(message: Message, state: FSMContext) -> None:
    if not message.text.strip().isdigit() or int(message.text) <= 0:
        await message.answer("Нужно положительное число минут.")
        return
    await state.update_data(duration=int(message.text))
    await state.set_state(AddService.price)
    await message.answer("Цена в рублях (число, 0 если не показывать):")


@admin_router.message(AddService.price, F.text)
async def add_price(message: Message, state: FSMContext) -> None:
    if not message.text.strip().isdigit():
        await message.answer("Нужно число (0 или больше).")
        return
    data = await state.get_data()
    service = await repo.add_service(data["name"], data["duration"], int(message.text))
    await state.clear()
    await message.answer(
        f"✅ Услуга добавлена: <b>{service.name}</b> · {service.duration_min} мин"
        + (f" · {service.price}₽" if service.price else ""),
        reply_markup=_menu(),
    )


# ── Working hours ─────────────────────────────────────────────────────────────

@admin_router.callback_query(F.data == "adm:hours")
async def hours_start(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(SetHours.picking_weekday)
    rows = [[InlineKeyboardButton(text=_WEEKDAYS_RU[i], callback_data=f"adm:wd:{i}")] for i in range(7)]
    await call.message.answer("Выберите день недели:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await call.answer()


@admin_router.callback_query(SetHours.picking_weekday, F.data.startswith("adm:wd:"))
async def hours_pick_weekday(call: CallbackQuery, state: FSMContext) -> None:
    weekday = int(call.data.split(":")[2])
    await state.update_data(weekday=weekday)
    await state.set_state(SetHours.entering_range)
    await call.message.answer(
        f"{_WEEKDAYS_RU[weekday]}: введите часы работы как <code>09:00-18:00</code> "
        f"или слово <code>выходной</code>."
    )
    await call.answer()


@admin_router.message(SetHours.entering_range, F.text)
async def hours_set_range(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    weekday = data["weekday"]
    text = message.text.strip().lower()
    if text in ("выходной", "off"):
        await repo.set_working_hours(weekday, dt.time(0, 0), dt.time(0, 0), is_open=False)
        await state.clear()
        await message.answer(f"{_WEEKDAYS_RU[weekday]}: выходной.", reply_markup=_menu())
        return
    try:
        start_s, end_s = text.split("-")
        opens = dt.datetime.strptime(start_s.strip(), "%H:%M").time()
        closes = dt.datetime.strptime(end_s.strip(), "%H:%M").time()
        if opens >= closes:
            raise ValueError
    except ValueError:
        await message.answer("Формат: <code>09:00-18:00</code> (начало раньше конца) или <code>выходной</code>.")
        return
    await repo.set_working_hours(weekday, opens, closes, is_open=True)
    await state.clear()
    await message.answer(
        f"✅ {_WEEKDAYS_RU[weekday]}: {opens.strftime('%H:%M')}–{closes.strftime('%H:%M')}",
        reply_markup=_menu(),
    )


# ── Bookings ──────────────────────────────────────────────────────────────────

@admin_router.callback_query(F.data == "adm:list")
async def list_bookings(call: CallbackQuery) -> None:
    bookings = await repo.upcoming_bookings(dt.datetime.utcnow())
    if not bookings:
        await call.message.answer("Ближайших записей нет.")
        await call.answer()
        return
    for b in bookings:
        service = await repo.get_service(b.service_id)
        name = service.name if service else "услуга"
        await call.message.answer(
            f"📌 <b>{name}</b>\n{b.date.strftime('%d.%m')} в {b.start_time.strftime('%H:%M')}\n"
            f"{b.client_name} · {b.client_phone or '—'}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="❌ Отменить", callback_data=f"adm:cancel:{b.id}")
            ]]),
        )
    await call.answer()


@admin_router.callback_query(F.data.startswith("adm:cancel:"))
async def cancel_booking(call: CallbackQuery) -> None:
    booking = await repo.cancel_booking(int(call.data.split(":")[2]))
    if booking is None:
        await call.answer("Запись не найдена или уже отменена", show_alert=True)
        return
    await call.message.edit_text("❌ Запись отменена.")
    await call.answer("Отменено")
    try:
        await call.bot.send_message(
            booking.client_tg_id,
            f"Ваша запись на {booking.date.strftime('%d.%m')} в "
            f"{booking.start_time.strftime('%H:%M')} отменена. Свяжитесь с нами, чтобы перенести.",
        )
    except Exception:  # noqa: BLE001 — best-effort notification
        pass
