"""FSM state groups for the client booking flow and admin actions."""
from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class BookingFlow(StatesGroup):
    choosing_service = State()
    choosing_day = State()
    choosing_slot = State()
    entering_name = State()
    entering_phone = State()
    confirming = State()


class AddService(StatesGroup):
    name = State()
    duration = State()
    price = State()


class SetHours(StatesGroup):
    picking_weekday = State()
    entering_range = State()
