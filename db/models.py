"""SQLAlchemy 2.0 models: services, weekly working hours, and bookings."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String, Time, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Service(Base):
    """A bookable service, e.g. 'Haircut' — 45 min, 1500 ₽."""

    __tablename__ = "services"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    duration_min: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[int] = mapped_column(Integer, default=0)  # in whole currency units
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    bookings: Mapped[list["Booking"]] = relationship(back_populates="service")


class WorkingHour(Base):
    """Opening hours for one weekday (0 = Monday ... 6 = Sunday)."""

    __tablename__ = "working_hours"
    __table_args__ = (UniqueConstraint("weekday", name="uq_working_hours_weekday"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)  # 0..6
    opens_at: Mapped[dt.time] = mapped_column(Time, nullable=False)
    closes_at: Mapped[dt.time] = mapped_column(Time, nullable=False)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True)


class Booking(Base):
    """A client's reserved slot for a service."""

    __tablename__ = "bookings"
    __table_args__ = (
        # One booking per exact start time — a coarse double-booking guard for a
        # single-specialist setup (overlap is also checked in the slot service).
        UniqueConstraint("date", "start_time", name="uq_booking_slot"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"), nullable=False)
    client_tg_id: Mapped[int] = mapped_column(Integer, nullable=False)
    client_name: Mapped[str] = mapped_column(String(200), nullable=False)
    client_phone: Mapped[str | None] = mapped_column(String(32))
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    start_time: Mapped[dt.time] = mapped_column(Time, nullable=False)
    duration_min: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="booked")  # booked | cancelled | done
    reminded: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(default=dt.datetime.utcnow)

    service: Mapped["Service"] = relationship(back_populates="bookings")
