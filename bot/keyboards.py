"""Inline and reply keyboards."""
from __future__ import annotations

import datetime as dt

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from db.models import Service

_WEEKDAYS_RU = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
_MONTHS_RU = ["", "янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="📅 Записаться", callback_data="book")]]
    )


def services_kb(services: list[Service]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            text=f"{s.name} · {s.duration_min} мин" + (f" · {s.price}₽" if s.price else ""),
            callback_data=f"svc:{s.id}",
        )]
        for s in services
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def days_kb(days: list[dt.date]) -> InlineKeyboardMarkup:
    rows, row = [], []
    for d in days:
        label = f"{_WEEKDAYS_RU[d.weekday()]} {d.day} {_MONTHS_RU[d.month]}"
        row.append(InlineKeyboardButton(text=label, callback_data=f"day:{d.isoformat()}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅️ Услуги", callback_data="back:services")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def slots_kb(times: list[dt.time]) -> InlineKeyboardMarkup:
    rows, row = [], []
    for t in times:
        row.append(InlineKeyboardButton(text=t.strftime("%H:%M"), callback_data=f"slot:{t.strftime('%H:%M')}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅️ Дни", callback_data="back:days")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def phone_request() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Поделиться телефоном", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm"),
            InlineKeyboardButton(text="❌ Отмена", callback_data="cancel"),
        ]]
    )
