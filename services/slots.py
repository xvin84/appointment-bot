"""Free-slot computation — the core scheduling logic.

Pure functions over plain ``datetime`` values (no database, no aiogram), so the
booking rules are easy to test and reason about. Given a day's opening hours, a
service duration, the already-booked intervals and an optional earliest start,
:func:`free_slots` returns the start times a client can actually pick.
"""
from __future__ import annotations

import datetime as dt

# Any fixed date works — we only do time arithmetic within a single day.
_REF = dt.date(2000, 1, 1)


def _add_minutes(t: dt.time, minutes: int) -> dt.time:
    return (dt.datetime.combine(_REF, t) + dt.timedelta(minutes=minutes)).time()


def _overlaps(start: dt.time, duration_min: int, other_start: dt.time, other_duration_min: int) -> bool:
    a_end = _add_minutes(start, duration_min)
    b_end = _add_minutes(other_start, other_duration_min)
    # Half-open intervals [start, end): they overlap iff each starts before the other ends.
    return start < b_end and other_start < a_end


def free_slots(
    *,
    opens_at: dt.time,
    closes_at: dt.time,
    duration_min: int,
    step_min: int,
    booked: list[tuple[dt.time, int]] | None = None,
    not_before: dt.time | None = None,
) -> list[dt.time]:
    """Return bookable start times within one day.

    Parameters
    ----------
    opens_at, closes_at:
        The day's working window. A service must finish by ``closes_at``.
    duration_min:
        Length of the service being booked.
    step_min:
        Granularity of candidate start times (e.g. every 30 minutes).
    booked:
        Existing bookings as ``(start_time, duration_min)`` pairs; any candidate
        overlapping one of them is excluded.
    not_before:
        Earliest allowed start (e.g. now + lead time for the current day). Slots
        before it are excluded.
    """
    if step_min <= 0 or duration_min <= 0 or opens_at >= closes_at:
        return []

    booked = booked or []
    slots: list[dt.time] = []
    candidate = opens_at
    while _add_minutes(candidate, duration_min) <= closes_at:
        if not_before is None or candidate >= not_before:
            if not any(_overlaps(candidate, duration_min, bs, bd) for bs, bd in booked):
                slots.append(candidate)
        candidate = _add_minutes(candidate, step_min)
    return slots
