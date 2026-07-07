from __future__ import annotations

import datetime as dt

from services.slots import free_slots


def t(h: int, m: int = 0) -> dt.time:
    return dt.time(h, m)


def test_basic_hourly_slots():
    slots = free_slots(opens_at=t(9), closes_at=t(12), duration_min=60, step_min=60)
    assert slots == [t(9), t(10), t(11)]  # 11:00 + 60 == 12:00, still fits


def test_service_must_finish_before_closing():
    # 60-min service, 30-min step, closes at 11:00 -> last start is 10:00.
    slots = free_slots(opens_at=t(9), closes_at=t(11), duration_min=60, step_min=30)
    assert slots == [t(9), t(9, 30), t(10)]


def test_booked_interval_is_excluded():
    slots = free_slots(
        opens_at=t(9), closes_at=t(12), duration_min=60, step_min=60,
        booked=[(t(10), 60)],
    )
    assert slots == [t(9), t(11)]  # 10:00 taken; adjacent 9 and 11 remain


def test_partial_overlap_excludes_candidate():
    # A 9:30-10:00 booking collides with a 9:00-10:00 candidate.
    slots = free_slots(
        opens_at=t(9), closes_at=t(11), duration_min=60, step_min=60,
        booked=[(t(9, 30), 30)],
    )
    assert slots == [t(10)]


def test_not_before_drops_early_slots():
    slots = free_slots(
        opens_at=t(9), closes_at=t(12), duration_min=60, step_min=60,
        not_before=t(10),
    )
    assert slots == [t(10), t(11)]


def test_closed_or_invalid_window_yields_nothing():
    assert free_slots(opens_at=t(12), closes_at=t(9), duration_min=30, step_min=30) == []
    assert free_slots(opens_at=t(9), closes_at=t(12), duration_min=0, step_min=30) == []


def test_service_longer_than_window():
    assert free_slots(opens_at=t(9), closes_at=t(10), duration_min=90, step_min=30) == []
