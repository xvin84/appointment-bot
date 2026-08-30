"""Application settings, loaded from environment / .env via pydantic-settings."""
from __future__ import annotations

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Telegram bot token from @BotFather.
    bot_token: str

    # Comma-separated Telegram user ids with admin access, e.g. "111,222".
    admin_ids: str = ""

    # Async SQLAlchemy database URL. SQLite by default — no external service needed.
    db_url: str = "sqlite+aiosqlite:///./appointments.db"

    # How many days ahead a client may book.
    booking_days_ahead: int = 14

    # Slot granularity in minutes (candidate start times step by this).
    slot_step_minutes: int = 30

    # Send a reminder this many hours before the appointment.
    reminder_hours_before: int = 3

    # Minimum lead time in minutes before the earliest bookable slot today.
    min_lead_minutes: int = 60

    # IANA timezone the business operates in.
    timezone: str = "Europe/Moscow"

    # Optional proxy for the Telegram API, e.g. "http://127.0.0.1:10809".
    # Leave empty to connect directly.
    bot_proxy: str = ""

    @field_validator("admin_ids")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @property
    def admin_id_list(self) -> list[int]:
        return [int(x) for x in self.admin_ids.replace(" ", "").split(",") if x]

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.admin_id_list


@lru_cache
def get_settings() -> Settings:
    return Settings()
