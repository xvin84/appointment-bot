"""Client booking flow: service → day → slot → name → phone → confirm."""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.keyboards import confirm_kb, days_kb, services_kb, slots_kb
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


async def _screen(bot: Bot, chat_id: int, state: FSMContext, text: str, markup=None) -> None:
    """Держим диалог в одном сообщении.

    Сначала пробуем отредактировать прошлый экран. Если Telegram править
    отказывается (сообщение слишком старое, уже удалено, текст совпадает),
    убираем его и шлём новое. Иначе на каждый шаг остаётся мусорная реплика,
    и к концу записи чат выглядит свалкой.
    """
    data = await state.get_data()
    mid = data.get("screen_id")
    if mid:
        try:
            await bot.edit_message_text(chat_id=chat_id, message_id=mid, text=text,
                                        reply_markup=markup)
            return
        except TelegramBadRequest:
            try:
                await bot.delete_message(chat_id, mid)
            except TelegramBadRequest:
                pass
    msg = await bot.send_message(chat_id, text, reply_markup=markup)
    await state.update_data(screen_id=msg.message_id)


async def _drop(message: Message) -> None:
    """Убираем реплику клиента: имя и телефон не должны висеть в ленте."""
    try:
        await message.delete()
    except TelegramBadRequest:
        pass


async def _show_services(target: Message, state: FSMContext, bot: Bot) -> None:
    services = await repo.list_active_services()
    if not services:
        await _screen(bot, target.chat.id, state, "Пока нет доступных услуг. Загляните позже 🙌")
        await state.clear()
        return
    await state.set_state(BookingFlow.choosing_service)
    await _screen(bot, target.chat.id, state, "Выберите услугу:",
                  markup=services_kb(services))


@booking_router.callback_query(F.data == "book")
async def start_booking(call: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    await state.clear()
    await state.update_data(screen_id=call.message.message_id)
    await _show_services(call.message, state, bot)
    await call.answer()


@booking_router.callback_query(F.data == "back:services")
async def back_to_services(call: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    await _show_services(call.message, state, bot)
    await call.answer()


@booking_router.callback_query(BookingFlow.choosing_service, F.data.startswith("svc:"))
async def choose_service(call: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    service_id = int(call.data.split(":")[1])
    service = await repo.get_service(service_id)
    if service is None or not service.is_active:
        await call.answer("Услуга недоступна", show_alert=True)
        return
    await state.update_data(service_id=service_id, service_name=service.name,
                            duration_min=service.duration_min)
    days = await bookable_days(_local_now().date())
    if not days:
        await _screen(bot, call.message.chat.id, state,
                      "Свободных дней сейчас нет. Попробуйте позже.")
        await call.answer()
        return
    await state.set_state(BookingFlow.choosing_day)
    await _screen(bot, call.message.chat.id, state,
                  f"Услуга: <b>{service.name}</b>\nВыберите день:", markup=days_kb(days))
    await call.answer()


@booking_router.callback_query(BookingFlow.choosing_day, F.data.startswith("day:"))
async def choose_day(call: CallbackQuery, state: FSMContext, bot: Bot) -> None:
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
    await _screen(
        bot, call.message.chat.id, state,
        f"Услуга: <b>{data['service_name']}</b>\nДень: <b>{_fmt_day(day)}</b>\nВыберите время:",
        markup=slots_kb(slots),
    )
    await call.answer()


@booking_router.callback_query(BookingFlow.choosing_slot, F.data == "back:days")
async def back_to_days(call: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    days = await bookable_days(_local_now().date())
    await state.set_state(BookingFlow.choosing_day)
    await _screen(bot, call.message.chat.id, state, "Выберите день:", markup=days_kb(days))
    await call.answer()


@booking_router.callback_query(BookingFlow.choosing_slot, F.data.startswith("slot:"))
async def choose_slot(call: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    await state.update_data(slot=call.data.split(":", 1)[1])
    await state.set_state(BookingFlow.entering_name)
    await _screen(bot, call.message.chat.id, state, "На чьё имя записать? Напишите имя:")
    await call.answer()


@booking_router.message(BookingFlow.entering_name, F.text)
async def enter_name(message: Message, state: FSMContext, bot: Bot) -> None:
    name = message.text.strip()
    await _drop(message)
    if not (2 <= len(name) <= 100):
        await _screen(bot, message.chat.id, state,
                      "Имя должно быть от 2 до 100 символов. Напишите ещё раз:")
        return
    await state.update_data(name=name)
    await state.set_state(BookingFlow.entering_phone)
    await _screen(bot, message.chat.id, state,
                  f"Имя: <b>{name}</b>\n\nТеперь напишите номер телефона:")


@booking_router.message(BookingFlow.entering_phone, F.contact)
async def enter_phone_contact(message: Message, state: FSMContext, bot: Bot) -> None:
    phone = message.contact.phone_number
    await _drop(message)
    await _to_confirm(message, state, phone, bot)


@booking_router.message(BookingFlow.entering_phone, F.text)
async def enter_phone_text(message: Message, state: FSMContext, bot: Bot) -> None:
    phone = message.text.strip()
    await _drop(message)
    digits = "".join(c for c in phone if c.isdigit())
    if len(digits) < 10:
        await _screen(bot, message.chat.id, state,
                      "Похоже, номер неполный. Напишите телефон ещё раз:")
        return
    await _to_confirm(message, state, phone, bot)


async def _to_confirm(message: Message, state: FSMContext, phone: str, bot: Bot) -> None:
    await state.update_data(phone=phone)
    data = await state.get_data()
    day = dt.date.fromisoformat(data["day"])
    await state.set_state(BookingFlow.confirming)
    await _screen(
        bot, message.chat.id, state,
        "Проверьте запись:\n\n"
        f"• Услуга: <b>{data['service_name']}</b>\n"
        f"• Дата: <b>{_fmt_day(day)}</b>\n"
        f"• Время: <b>{data['slot']}</b>\n"
        f"• Имя: <b>{data['name']}</b>\n"
        f"• Телефон: <b>{phone}</b>\n\n"
        "Всё верно?",
        markup=confirm_kb(),
    )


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
    if booking is None:
        await _screen(bot, call.message.chat.id, state,
            "К сожалению, это время только что заняли 😔 Попробуйте выбрать другое — /start")
        await state.clear()
        await call.answer()
        return

    await _screen(
        bot, call.message.chat.id, state,
        f"Готово! Вы записаны ✅\n\n"
        f"<b>{data['service_name']}</b>\n{_fmt_day(day)} в {data['slot']}\n\n"
        f"Мы напомним заранее. Чтобы отменить — свяжитесь с нами.")
    await state.clear()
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
