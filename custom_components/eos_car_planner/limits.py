"""Raises the charge limits for a trip and sets them back afterwards.

This is the only part of the planner that changes other entities: the car's charge limit and, if configured, the
planner's own maximum. It does so only for trips with "Raise the charge limit for this trip" ticked, or for all
trips with the option "Raise the limit automatically". When: see `raise_time()` in model.py.

It works like a thermostat, not like a script: `_step()` compares what should be with what is, and does the next
thing. It runs every minute and after every change, so it simply goes on after a restart or a failure.

Saved (with the trips):
- `active`: trips the limit is raised for: key -> {"source", "departure"}.
- `records`: limits we changed: entity -> {"previous", "set", "from", "written", "attempts"}. The record is
  saved before the limit is written, so the previous value cannot get lost. Plus "asked", when the car made
  another value ("set") of the one we asked for, see `_rounded()`.
- `released`: entity -> trips for which the user changed this limit by hand. We keep off for those.
- `dismissed`: trips that must not be raised again, after "Set back now" or a change by hand.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
from math import ceil
from typing import TYPE_CHECKING, Any

from homeassistant.components.number import ATTR_MAX, ATTR_MIN, ATTR_STEP
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import State, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from .const import DOMAIN, MIN_HOME_TIME, WINDOW
from .model import MAX_TRIP, Occurrence, raise_time, to_instant

if TYPE_CHECKING:
    from .manager import TripManager

_LOGGER = logging.getLogger(__name__)

CHOSEN = "chosen"
AUTOMATIC = "automatic"

# A car integration may show the new value at once and correct it at its next poll (Škoda: every 5 min). So a
# value that returns to the old one within this time was not taken by the car.
SETTLE = timedelta(minutes=15)
# No answer at all for this long after writing: not taken.
READBACK = timedelta(minutes=2)
RETRY = timedelta(minutes=5)
# Raising stops after this many attempts (the user can press "Try again"). Setting back never gives up.
MAX_RAISE_ATTEMPTS = 3
# Another value must last this long to count as changed by hand, unless a user of Home Assistant set it.
HAND_CHANGE = timedelta(minutes=2)
# A problem lasting this long also appears under Settings -> Repairs.
REPAIR_AFTER = timedelta(minutes=10)
WRITE_TIMEOUT = 60

UNAVAILABLE = "unavailable"
NOT_TAKEN = "not_taken"
FAILED = "failed"


def trip_key(occ: Occurrence) -> str:
    """A single trip keeps its key when it moves to another day."""
    return f"{occ.uid}/{occ.day.isoformat()}" if occ.recurring else occ.uid


def same(a: float | None, b: float | None) -> bool:
    return a is not None and b is not None and abs(a - b) < 0.01


def _rounded(asked: float, value: float) -> bool:
    """Is `value` what a car with coarser steps than its entity says (5 or 10 %) makes of `asked`?"""
    return any(value % step == 0 and asked % step != 0 and abs(value - asked) < step for step in (5, 10))


@dataclass(frozen=True)
class Limit:
    """The lowest charge limit that is known."""

    level: float
    entity_id: str
    name: str


@dataclass
class Problem:
    """Something the user has to know, whatever the warning setting is."""

    kind: str
    since: datetime
    restoring: bool
    detail: str = ""


class LimitControl:
    """Owned by the manager."""

    def __init__(self, manager: TripManager) -> None:
        self.manager = manager
        self.hass = manager.hass
        self.active: dict[str, dict[str, Any]] = {}
        self.records: dict[str, dict[str, Any]] = {}
        self.released: dict[str, list[str]] = {}
        self.dismissed: list[str] = []
        self.problems: dict[str, Problem] = {}
        self._deviates_since: dict[str, datetime] = {}
        self._lock = asyncio.Lock()

    # ---- storage ----

    def as_dict(self) -> dict[str, Any]:
        return {
            "active": self.active,
            "records": self.records,
            "released": self.released,
            "dismissed": self.dismissed,
        }

    def load(self, data: dict[str, Any]) -> None:
        self.active = {k: dict(v) for k, v in data.get("active", {}).items()}
        self.records = {k: dict(v) for k, v in data.get("records", {}).items()}
        self.released = {k: list(v) for k, v in data.get("released", {}).items()}
        self.dismissed = list(data.get("dismissed", []))

    # ---- reading the limits ----

    @property
    def entities(self) -> list[str]:
        """The limits to raise. Without a car limit there is nothing to raise."""
        return self.manager.limit_entities if self.manager.car_limit_entity else []

    def _state(self, entity_id: str) -> State | None:
        return self.hass.states.get(entity_id)

    def value(self, entity_id: str) -> float | None:
        state = self._state(entity_id)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        try:
            return float(state.state)
        except ValueError:
            return None

    def step_up(self, entity_id: str, level: float) -> float:
        """The lowest value the entity accepts that is at least `level`; its maximum if there is none."""
        state = self._state(entity_id)
        attributes = state.attributes if state else {}
        low = float(attributes.get(ATTR_MIN, 0))
        high = float(attributes.get(ATTR_MAX, 100))
        step = float(attributes.get(ATTR_STEP) or 1)
        if level <= low:
            return low
        raised = round(low + ceil(round((level - low) / step, 6)) * step, 3)
        if raised <= high:
            return raised
        return round(low + int((high - low) / step + 1e-6) * step, 3)

    def base(self, entity_id: str) -> float | None:
        """The limit as it is without our raise."""
        record = self.records.get(entity_id)
        return record["previous"] if record else self.value(entity_id)

    def _lowest(self, values: dict[str, float | None]) -> Limit | None:
        known = {e: v for e, v in values.items() if v is not None}
        if not known:
            return None
        entity_id = min(known, key=known.__getitem__)
        return Limit(known[entity_id], entity_id, self.name(entity_id))

    @property
    def normal(self) -> Limit | None:
        """The lowest limit without our raise."""
        return self._lowest({e: self.base(e) for e in self.manager.limit_entities})

    def base_limit(self) -> float | None:
        return self.normal.level if self.normal else None

    def limit_for(self, occ: Occurrence) -> Limit | None:
        """The limit this trip meets: a raise for another trip is gone by then."""
        if trip_key(occ) in self.active:
            return self._lowest({e: self.value(e) for e in self.manager.limit_entities})
        return self.normal

    def exceeds(self, occ: Occurrence) -> bool:
        """The one place that decides whether a trip needs more than the limit."""
        limit = self.limit_for(occ)
        return limit is not None and self.manager.level(occ) > limit.level

    def trip_state(self, occ: Occurrence) -> str | None:
        """None, or: raised | raising | planned (will be raised later) | over."""
        key = trip_key(occ)
        if not self.exceeds(occ):
            return "raised" if key in self.active else None
        if self._working_on(key):
            return "raising"
        if key not in self.active and self.will_raise(occ):
            return "planned"
        return "over"

    def reachable(self, occ: Occurrence) -> float | None:
        """The effective limit after raising for this trip."""
        level = self.manager.level(occ)
        values = [
            max(value, self.step_up(entity_id, level))
            for entity_id in self.entities
            if (value := self.base(entity_id)) is not None
        ]
        return min(values) if values else None

    @property
    def highest(self) -> float | None:
        """The effective limit when everything is raised as far as possible; None if nothing can be raised."""
        values = [max(v, self.step_up(e, 100)) for e in self.entities if (v := self.base(e)) is not None]
        return min(values) if values else None

    def _working_on(self, key: str) -> bool:
        """Is this trip's raise still being written ?"""
        if key not in self.active:
            return False
        return any(
            key not in self.released.get(entity_id, [])
            and (
                self.records[entity_id]["attempts"] < MAX_RAISE_ATTEMPTS
                and not same(self.value(entity_id), self.records[entity_id]["set"])
                if entity_id in self.records
                else self.value(entity_id) is None
            )
            for entity_id in self.entities
        )

    def will_raise(self, occ: Occurrence) -> bool:
        """Is the limit to be raised for this trip, now or later?"""
        key = trip_key(occ)
        reachable = self.reachable(occ)
        base = self.base_limit()
        return (
            (occ.raise_limit or self.manager.auto_raise)
            and bool(self.entities)
            and key not in self.dismissed
            and base is not None
            and reachable is not None
            and self.manager.level(occ) > base
            and reachable > base
        )

    def raise_time(self, occ: Occurrence) -> datetime:
        return raise_time(self.manager.book, occ, dt_util.get_default_time_zone(), WINDOW, MIN_HOME_TIME)

    def chosen(self, occ: Occurrence) -> bool:
        """What the checkbox shows."""
        return occ.raise_limit and trip_key(occ) not in self.dismissed

    # ---- what the user does ----

    def choose(self, key: str) -> None:
        """This trip was saved with the checkbox ticked: the newest word of the user, whatever happened before."""
        if key in self.dismissed:
            self.dismissed.remove(key)
        for keys in self.released.values():
            if key in keys:
                keys.remove(key)
        self._retry()

    def _retry(self) -> None:
        for record in self.records.values():
            if record["attempts"] >= MAX_RAISE_ATTEMPTS:
                record.update(attempts=0, written=None)

    async def async_retry(self) -> None:
        """Try again after raising was given up."""
        self._retry()
        await self.async_step()

    async def async_set_back(self) -> None:
        """Set back now, for all trips, and do not raise again for them."""
        self._dismiss(list(self.active))
        self.active.clear()
        for record in self.records.values():  # try at once, even in the middle of a retry pause
            record["written"] = None
        await self.async_step(force_save=True)

    def moved(self, old_uid: str, new_uid: str, day: Any) -> None:
        """"This and all following" gave the later part of a series a new uid."""

        def rename(key: str) -> str:
            uid, _, key_day = key.partition("/")
            return f"{new_uid}/{key_day}" if uid == old_uid and key_day >= day.isoformat() else key

        self.active = {rename(k): v for k, v in self.active.items()}
        self.dismissed = [rename(k) for k in self.dismissed]
        self.released = {e: [rename(k) for k in keys] for e, keys in self.released.items()}

    def _dismiss(self, keys: list[str]) -> None:
        self.dismissed += [k for k in keys if k not in self.dismissed]

    # ---- the control loop ----

    async def async_step(self, force_save: bool = False) -> None:
        """Compare and act. Never two at a time."""
        async with self._lock:
            before = repr(self.as_dict())
            shown = repr(self.describe())
            now = dt_util.utcnow()
            self._update_active(now)
            writes = [w for e in {*self.records, *self.entities} if (w := self._step(e, now)) is not None]
            if force_save or repr(self.as_dict()) != before:
                await self.manager.async_save()
            for entity_id, value in writes:
                await self._write(entity_id, value)
            self._report(now)
        self.manager.async_publish(trips_changed=repr(self.describe()) != shown)

    def _ahead(self, occ: Occurrence, now: datetime) -> bool:
        return to_instant(occ.departure, dt_util.get_default_time_zone()) > now

    def _update_active(self, now: datetime) -> None:
        """End what is over, and start what is due."""
        manager = self.manager
        base = self.base_limit()
        for key, info in list(self.active.items()):
            uid, _, day = key.partition("/")
            occ = manager.book.find(uid, day or None)
            keep = (
                bool(self.entities)
                and occ is not None
                and not occ.off
                and self._ahead(occ, now)
                and (base is None or manager.level(occ) > base)
                and (occ.raise_limit or manager.auto_raise)
                and self.raise_time(occ) <= now
            )
            if keep:
                info["departure"] = occ.departure.isoformat()
            else:
                del self.active[key]
        local_now = dt_util.as_local(now).replace(tzinfo=None)
        for occ in manager.book.occurrences(local_now - timedelta(hours=2), local_now + WINDOW + MAX_TRIP):
            key = trip_key(occ)
            if key not in self.active and self._ahead(occ, now) and self.will_raise(occ) and self.raise_time(occ) <= now:
                source = CHOSEN if occ.raise_limit else AUTOMATIC
                self.active[key] = {"source": source, "departure": occ.departure.isoformat()}
        # forget trips that are over
        self.dismissed = [k for k in self.dismissed if self._exists(k, now)]
        self.released = {e: live for e, keys in self.released.items() if (live := [k for k in keys if k in self.active])}

    def _exists(self, key: str, now: datetime) -> bool:
        uid, _, day = key.partition("/")
        occ = self.manager.book.find(uid, day or None)
        return occ is not None and self._ahead(occ, now)

    def _wanted(self, entity_id: str) -> float | None:
        """The value this limit needs for the active trips, or None."""
        if entity_id not in self.entities:
            return None
        levels = [
            self.manager.level(occ)
            for key in self.active
            if key not in self.released.get(entity_id, [])
            and (occ := self.manager.book.find(*self._split(key))) is not None
        ]
        return self.step_up(entity_id, max(levels)) if levels else None

    @staticmethod
    def _split(key: str) -> tuple[str, str | None]:
        uid, _, day = key.partition("/")
        return uid, day or None

    def _step(self, entity_id: str, now: datetime) -> tuple[str, float] | None:
        """The next thing to do for one limit. Returns a value to write, if any."""
        value = self.value(entity_id)
        record = self.records.get(entity_id)

        if record and value is not None and self._changed_by_hand(entity_id, record, value, now):
            _LOGGER.info("%s was changed by hand to %s; it stays like that", entity_id, value)
            del self.records[entity_id]
            self.problems.pop(entity_id, None)
            self.released[entity_id] = list(self.active)
            self._dismiss(list(self.active))
            return None

        wanted = self._wanted(entity_id)
        if record is None:
            if wanted is None:
                self.problems.pop(entity_id, None)
                return None
            if value is None:
                self._problem(entity_id, UNAVAILABLE, now, restoring=False)
                return None
            self.problems.pop(entity_id, None)
            if wanted <= value:
                return None
            record = self.records[entity_id] = {
                "previous": value, "set": wanted, "from": value, "written": None, "attempts": 0,
            }

        if entity_id in self._deviates_since:
            return None  # maybe changed by hand: wait and see, write nothing

        goal = max(wanted, record["previous"]) if wanted is not None else record["previous"]
        restoring = same(goal, record["previous"])
        if same(goal, record.get("asked")):
            goal = record["set"]  # the car's version of it
        if not same(goal, record["set"]):
            record.update({"from": record["set"] if value is None else value, "set": goal, "written": None, "attempts": 0})
            record.pop("asked", None)
            self.problems.pop(entity_id, None)

        if value is None:
            self._problem(entity_id, UNAVAILABLE, now, restoring)
            return None
        written = dt_util.parse_datetime(record["written"]) if record["written"] else None
        if same(value, goal):
            settled = written is None or now - written >= SETTLE
            if settled or record["attempts"] <= 1:
                self.problems.pop(entity_id, None)  # after a failure only when the value has lasted
            if settled and restoring:
                del self.records[entity_id]
            elif settled:
                record["attempts"] = min(record["attempts"], 1)
            return None
        if written and now - written >= READBACK:
            self._problem(entity_id, NOT_TAKEN, now, restoring)
        if not restoring and record["attempts"] >= MAX_RAISE_ATTEMPTS:
            return None
        if written and now - written < RETRY:
            return None
        record.update(written=now.isoformat(), attempts=record["attempts"] + 1)
        return entity_id, goal

    def _changed_by_hand(self, entity_id: str, record: dict[str, Any], value: float, now: datetime) -> bool:
        if same(value, record["set"]):
            self._deviates_since.pop(entity_id, None)
            return False
        written = dt_util.parse_datetime(record["written"]) if record["written"] else None
        state = self._state(entity_id)
        by_user = (
            state is not None
            and state.context.user_id is not None
            and written is not None
            and state.last_changed > written
        )
        if not by_user and written and state and _rounded(record["set"], value) and state.last_changed - written < SETTLE:
            record.update({"asked": record["set"], "set": value})  # keeps "previous": it is still set back
            self._deviates_since.pop(entity_id, None)
            return False
        if same(value, record["from"]) and not by_user and (written is None or now - written < SETTLE or record["attempts"] > 1):
            self._deviates_since.pop(entity_id, None)
            return False  # not written yet, or not taken by the car
        since = self._deviates_since.setdefault(entity_id, now)
        if by_user or now - since >= HAND_CHANGE:
            self._deviates_since.pop(entity_id, None)
            return True
        return False

    async def _write(self, entity_id: str, value: float) -> None:
        domain = entity_id.partition(".")[0]
        _LOGGER.info("Setting %s to %s", entity_id, value)
        try:
            async with asyncio.timeout(WRITE_TIMEOUT):
                await self.hass.services.async_call(
                    domain, "set_value", {"entity_id": entity_id, "value": value}, blocking=True
                )
        except Exception as err:  # noqa: BLE001 - whatever the car's integration raises; the other limits go on
            detail = str(err) or type(err).__name__
            _LOGGER.warning("Could not set %s to %s: %s", entity_id, value, detail)
            record = self.records.get(entity_id)
            restoring = record is None or same(value, record["previous"])
            self._problem(entity_id, FAILED, dt_util.utcnow(), restoring, detail)

    # ---- telling the user ----

    def _problem(self, entity_id: str, kind: str, now: datetime, restoring: bool, detail: str = "") -> None:
        old = self.problems.get(entity_id)
        if old and old.restoring == restoring:
            if kind == NOT_TAKEN and old.kind == FAILED:
                return  # the reason is more helpful
            self.problems[entity_id] = Problem(kind, old.since, restoring, detail)
        else:
            self.problems[entity_id] = Problem(kind, now, restoring, detail)

    @callback
    def _report(self, now: datetime) -> None:
        for entity_id in {*self.manager.limit_entities, *self.records, *self.problems}:
            for restoring in (False, True):
                key = "restore_failed" if restoring else "raise_failed"
                issue_id = f"{key}_{entity_id}"
                problem = self.problems.get(entity_id)
                if problem is None or problem.restoring != restoring:
                    ir.async_delete_issue(self.hass, DOMAIN, issue_id)
                elif now - problem.since >= REPAIR_AFTER:
                    ir.async_create_issue(
                        self.hass,
                        DOMAIN,
                        issue_id,
                        is_fixable=False,
                        severity=ir.IssueSeverity.ERROR,
                        translation_key=key,
                        translation_placeholders={
                            "name": self.name(entity_id),
                            "value": f"{self.records[entity_id]['set']:g}" if entity_id in self.records else "?",
                        },
                    )

    def name(self, entity_id: str) -> str:
        state = self._state(entity_id)
        return state.name if state else entity_id

    def describe(self) -> dict[str, Any] | None:
        """For the card: what is raised, for which trips, and what went wrong."""
        setting_back = any(not same(self.value(e), r["set"]) for e, r in self.records.items())
        if not self.active and not self.problems and not setting_back:
            return None
        trips = []
        for key, info in self.active.items():
            if occ := self.manager.book.find(*self._split(key)):
                trips.append(
                    {"name": occ.name, "departure": occ.departure.isoformat(timespec="minutes"), "source": info["source"]}
                )
        return {
            "trips": sorted(trips, key=lambda t: t["departure"]),
            "limits": [
                {"name": self.name(e), "previous": r["previous"], "set": r["set"], "value": self.value(e)}
                for e, r in self.records.items()
            ],
            "by_hand": [self.name(e) for e in self.released],
            "problems": [
                {
                    "name": self.name(e),
                    "kind": p.kind,
                    "restoring": p.restoring,
                    "detail": p.detail,
                    "set": self.records[e]["set"] if e in self.records else None,
                    "given_up": not p.restoring and e in self.records and self.records[e]["attempts"] >= MAX_RAISE_ATTEMPTS,
                }
                for e, p in self.problems.items()
            ],
        }
