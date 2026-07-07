"""Client booking flow: service → day → slot → name → phone → confirm."""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove

from bot.keyboards import confirm_kb, days_kb, phone_request, services_kb, slots_kb
from bot.states import BookingFlow
from core.config import get_settings
from db import repository as repo
from services.booking import available_slots, bookable_days

booking_router = Router()
settings = get_settings()

_WEEKDAYS_RU = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]


def _local_now() -> dt.datetime:
    return dt.datetime.now(ZoneInfo(settings.timezone)).replace(tzinfo=None)


def _fmt_day(d: dt.date) -> str:
    return f"{d.day:02d}.{d.month:02d} ({_WEEKDAYS_RU[d.weekday()]})"


async def _show_services(target: Message, state: FSMContext) -> None:
    services = await repo.list_active_services()
    if not services:
        await target.answer("Пока нет доступных услуг. Загляните позже 🙌")
        await state.clear()
        return
    await state.set_state(BookingFlow.choosing_service)
    await target.answer("Выберите услугу:", reply_markup=services_kb(services))


@booking_router.callback_query(F.data == "book")
async def start_booking(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await _show_services(call.message, state)
    await call.answer()


@booking_router.callback_query(F.data == "back:services")
async def back_to_services(call: CallbackQuery, state: FSMContext) -> None:
    await _show_services(call.message, state)
    await call.answer()


@booking_router.callback_query(BookingFlow.choosing_service, F.data.startswith("svc:"))
async def choose_service(call: CallbackQuery, state: FSMContext) -> None:
    service_id = int(call.data.split(":")[1])
    service = await repo.get_service(service_id)
    if service is None or not service.is_active:
        await call.answer("Услуга недоступна", show_alert=True)
        return
    await state.update_data(service_id=service_id, service_name=service.name,
                            duration_min=service.duration_min)
    days = await bookable_days(_local_now().date())
    if not days:
        await call.message.answer("Свободных дней сейчас нет. Попробуйте позже.")
        await call.answer()
        return
    await state.set_state(BookingFlow.choosing_day)
    await call.message.edit_text(f"Услуга: <b>{service.name}</b>\nВыберите день:",
                                 reply_markup=days_kb(days))
    await call.answer()


@booking_router.callback_query(BookingFlow.choosing_day, F.data.startswith("day:"))
async def choose_day(call: CallbackQuery, state: FSMContext) -> None:
    day = dt.date.fromisoformat(call.data.split(":", 1)[1])
    data = await state.get_data()
    service = await repo.get_service(data["service_id"])
    if service is None:
        await call.answer("Услуга недоступна", show_alert=True)
        return
    slots = await available_slots(day, service, _local_now())
    if not slots:
        await call.answer("На этот день нет свободного времени", show_alert=True)
        return
    await state.update_data(day=day.isoformat())
    await state.set_state(BookingFlow.choosing_slot)
    await call.message.edit_text(
        f"Услуга: <b>{data['service_name']}</b>\nДень: <b>{_fmt_day(day)}</b>\nВыберите время:",
        reply_markup=slots_kb(slots),
    )
    await call.answer()


@booking_router.callback_query(BookingFlow.choosing_slot, F.data == "back:days")
async def back_to_days(call: CallbackQuery, state: FSMContext) -> None:
    days = await bookable_days(_local_now().date())
    await state.set_state(BookingFlow.choosing_day)
    await call.message.edit_text("Выберите день:", reply_markup=days_kb(days))
    await call.answer()


@booking_router.callback_query(BookingFlow.choosing_slot, F.data.startswith("slot:"))
async def choose_slot(call: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(slot=call.data.split(":", 1)[1])
    await state.set_state(BookingFlow.entering_name)
    await call.message.edit_text("На чьё имя записать? Напишите имя:")
    await call.answer()


@booking_router.message(BookingFlow.entering_name, F.text)
async def enter_name(message: Message, state: FSMContext) -> None:
    name = message.text.strip()
    if not (2 <= len(name) <= 100):
        await message.answer("Пожалуйста, введите имя (2–100 символов).")
        return
    await state.update_data(name=name)
    await state.set_state(BookingFlow.entering_phone)
    await message.answer(
        "Оставьте номер телефона — по кнопке ниже или сообщением:",
        reply_markup=phone_request(),
    )


@booking_router.message(BookingFlow.entering_phone, F.contact)
async def enter_phone_contact(message: Message, state: FSMContext) -> None:
    await _to_confirm(message, state, message.contact.phone_number)


@booking_router.message(BookingFlow.entering_phone, F.text)
async def enter_phone_text(message: Message, state: FSMContext) -> None:
    phone = message.text.strip()
    digits = "".join(c for c in phone if c.isdigit())
    if len(digits) < 10:
        await message.answer("Похоже, номер неполный. Введите телефон ещё раз.")
        return
    await _to_confirm(message, state, phone)


async def _to_confirm(message: Message, state: FSMContext, phone: str) -> None:
    await state.update_data(phone=phone)
    data = await state.get_data()
    day = dt.date.fromisoformat(data["day"])
    await state.set_state(BookingFlow.confirming)
    await message.answer(
        "Проверьте запись:\n\n"
        f"• Услуга: <b>{data['service_name']}</b>\n"
        f"• Дата: <b>{_fmt_day(day)}</b>\n"
        f"• Время: <b>{data['slot']}</b>\n"
        f"• Имя: <b>{data['name']}</b>\n"
        f"• Телефон: <b>{phone}</b>",
        reply_markup=ReplyKeyboardRemove(),
    )
    await message.answer("Всё верно?", reply_markup=confirm_kb())


@booking_router.callback_query(BookingFlow.confirming, F.data == "confirm")
async def confirm(call: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    day = dt.date.fromisoformat(data["day"])
    slot = dt.datetime.strptime(data["slot"], "%H:%M").time()

    booking = await repo.create_booking(
        service_id=data["service_id"], client_tg_id=call.from_user.id,
        client_name=data["name"], client_phone=data["phone"],
        date=day, start_time=slot, duration_min=data["duration_min"],
    )
    await state.clear()

    if booking is None:
        await call.message.edit_text(
            "К сожалению, это время только что заняли 😔 Попробуйте выбрать другое — /start"
        )
        await call.answer()
        return

    await call.message.edit_text(
        f"Готово! Вы записаны ✅\n\n"
        f"<b>{data['service_name']}</b>\n{_fmt_day(day)} в {data['slot']}\n\n"
        f"Мы напомним заранее. Чтобы отменить — свяжитесь с нами."
    )
    await call.answer("Записано!")

    for admin_id in settings.admin_id_list:
        try:
            await bot.send_message(
                admin_id,
                f"🆕 Новая запись\n\n"
                f"{data['service_name']}\n{_fmt_day(day)} в {data['slot']}\n"
                f"{data['name']} · {data['phone']}\n"
                f"tg id: <code>{call.from_user.id}</code>",
            )
        except Exception:  # noqa: BLE001 — admin notification is best-effort
            pass


@booking_router.callback_query(F.data == "cancel")
async def cancel(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.message.edit_text("Запись отменена. Начать заново — /start")
    await call.answer()
