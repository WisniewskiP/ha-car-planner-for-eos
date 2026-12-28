"""The charging goal the planner hands on: the same rules as the EOS package (eos/car_to_eos.yaml). Pure Python.

EOS takes one goal per car: a level, a deadline, a maximum and the earliest start. Energiezentrale takes a departure
and a level and passes them to EOS itself.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, tzinfo

from .model import Plan, to_instant

NO_TRIP_AHEAD = timedelta(days=7)  # beyond EOS's horizon: only the minimum counts
LATE = timedelta(hours=1)  # charge start when the car is away and its return is past or unknown
STARTED = timedelta(minutes=10)  # charge start when the car is home: a moment just past


@dataclass(frozen=True)
class Settings:
    minimum: float  # comfort minimum, also when no trip is near
    maximum: float  # the lowest of the planner's maximum and the car's charge limit, as they are now
    default_level: float  # trips without their own level; the fallback
    fallback_time: time  # the fallback departure, every day
    arrival_time: time  # the usual return, when the trip under way has none


@dataclass(frozen=True)
class EosGoal:
    """What EOS's car device gets."""

    deadline: datetime  # aware, local
    min_level: int
    max_level: int
    charge_start: datetime  # aware, local
    fallback: bool
    trip: str | None


@dataclass(frozen=True)
class EzGoal:
    """What Energiezentrale's single goal gets. No departure: no goal."""

    departure: datetime | None  # aware, local
    level: int
    fallback: bool
    trip: str | None


def fallback_departure(now: datetime, tz: tzinfo, at: time) -> datetime:
    """The next `at`, from now on. Charges too often rather than too little."""
    local = now.astimezone(tz).replace(tzinfo=None)
    day = local.date()
    if local.time() >= at:
        day += timedelta(days=1)
    return to_instant(datetime.combine(day, at), tz).astimezone(tz)


def _departure(plan: Plan, ok: bool, now: datetime, tz: tzinfo, settings: Settings) -> tuple[datetime | None, float]:
    """Departure (None: no trip) and the level wanted for it."""
    if not ok:  # the trips known all the same (entered again, from calendars) may need it earlier or more
        departure = fallback_departure(now, tz, settings.fallback_time)
        if plan.next and now < (known := to_instant(plan.next.departure, tz)) < departure:
            departure = known.astimezone(tz)
        return departure, max(settings.default_level, plan.needed_level or 0)
    if plan.next is None:
        return None, settings.default_level
    level = settings.default_level if plan.needed_level is None else plan.needed_level
    return to_instant(plan.next.departure, tz).astimezone(tz), level


def eos_goal(plan: Plan, ok: bool, now: datetime, tz: tzinfo, settings: Settings, home: bool, window: timedelta) -> EosGoal:
    now = now.astimezone(tz).replace(second=0, microsecond=0)
    departure, level = _departure(plan, ok, now, tz, settings)
    deadline = departure or now + NO_TRIP_AHEAD
    near = deadline - now <= window
    min_level = min(max(level, settings.minimum) if near else settings.minimum, settings.maximum)
    if home:
        start = now - STARTED
    else:
        arrival = to_instant(datetime.combine(now.date(), settings.arrival_time), tz).astimezone(tz)
        if ok and plan.under_way and plan.under_way.return_:
            arrival = to_instant(plan.under_way.return_, tz).astimezone(tz)
        start = arrival if now < arrival < deadline else now + LATE
    trip = None if not ok else plan.next.name if plan.next else None
    return EosGoal(deadline, int(min_level), int(settings.maximum), start, not ok, trip)


def ez_goal(plan: Plan, ok: bool, now: datetime, tz: tzinfo, settings: Settings) -> EzGoal:
    departure, level = _departure(plan, ok, now, tz, settings)
    level = max(1, min(int(min(level, settings.maximum)), 100))
    trip = None if not ok else plan.next.name if plan.next else None
    return EzGoal(departure, level, not ok, trip)
