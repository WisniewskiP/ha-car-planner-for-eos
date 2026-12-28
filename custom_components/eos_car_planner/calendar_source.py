"""Reads the chosen Home Assistant calendars and turns marked events into trips (see calendar_trips.py).

The event stays the only copy: these trips are read-only in the planner. When a calendar cannot be read, its
last known trips stay (they are stored with the planner's own trips): "no trips" must not be mistaken for
"calendar broken", and when unsure, charge.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.util import dt as dt_util

from .calendar_trips import calendar_trips
from .const import CALENDAR_AHEAD, CALENDAR_BEHIND, CALENDAR_EVERY_MIN, CALENDAR_ISSUE_AFTER, DOMAIN, ISSUE_CALENDAR
from .model import Trip

if TYPE_CHECKING:
    from .manager import TripManager

_LOGGER = logging.getLogger(__name__)

READ_TIMEOUT = 60  # seconds, for one calendar

OK = "ok"
FAILING = "failing"
NOT_READ = "not_read"


class CalendarReader:
    def __init__(self, manager: TripManager) -> None:
        self.manager = manager
        self.read_at: dict[str, str] = {}  # entity -> last successful read (ISO), stored
        self.failing_since: dict[str, datetime] = {}
        self._reading = False

    # ---- storage: the last known trips of each calendar ----

    def as_dict(self) -> dict[str, Any]:
        book = self.manager.book
        return {
            entity: {"read": self.read_at.get(entity), "trips": [t.as_dict() for t in book.calendar_trips(entity)]}
            for entity in self.manager.calendars
        }

    def load(self, data: dict[str, Any]) -> None:
        for entity, item in data.items():
            if entity in self.manager.calendars:
                self.manager.book.set_calendar(entity, [Trip.from_dict(t) for t in item.get("trips", [])])
                if item.get("read"):
                    self.read_at[entity] = item["read"]

    # ---- reading ----

    def due(self, now: datetime) -> bool:
        if not self.manager.calendars or self._reading:
            return False
        unsure = any(e not in self.read_at or e in self.failing_since for e in self.manager.calendars)
        return unsure or now.minute % CALENDAR_EVERY_MIN == 0

    def state(self, entity: str) -> str:
        if entity in self.failing_since:
            return FAILING
        return OK if entity in self.read_at else NOT_READ

    async def async_read(self) -> bool:
        """Read every calendar; True if trips changed."""
        if self._reading:
            return False
        self._reading = True
        try:
            changed = False
            for entity in self.manager.calendars:
                changed |= await self._async_read_one(entity)
            self._report()
            return changed
        finally:
            self._reading = False

    async def _async_read_one(self, entity: str) -> bool:
        manager = self.manager
        hass = manager.hass
        now = dt_util.now()
        try:
            state = hass.states.get(entity)
            if state is None or state.state == STATE_UNAVAILABLE:
                raise LookupError("unavailable")
            if _own(hass, entity):
                raise LookupError("the planner's own calendar")
            async with asyncio.timeout(READ_TIMEOUT):  # one that hangs must not stop the reading of the others
                response = await hass.services.async_call(
                    "calendar",
                    "get_events",
                    {"entity_id": entity, "start_date_time": now - CALENDAR_BEHIND, "end_date_time": now + CALENDAR_AHEAD},
                    blocking=True,
                    return_response=True,
                )
            events = response[entity]["events"]  # type: ignore[index]
        except Exception as err:  # noqa: BLE001 - any failure: keep the last known trips
            if entity not in self.failing_since:
                _LOGGER.warning("Cannot read the calendar %s, keeping its last known trips: %s", entity, err or type(err).__name__)
                self.failing_since[entity] = now
            return False
        if entity in self.failing_since:
            _LOGGER.info("The calendar %s can be read again", entity)
            del self.failing_since[entity]
        settings = manager.goal_settings
        trips = calendar_trips(
            entity, events, manager.calendar_marker, dt_util.get_default_time_zone(),
            settings.fallback_time, settings.arrival_time,
        )
        first_read = entity not in self.read_at
        self.read_at[entity] = now.isoformat(timespec="seconds")
        old = sorted((t.as_dict() for t in manager.book.calendar_trips(entity)), key=lambda d: d["uid"])
        new = sorted((t.as_dict() for t in trips), key=lambda d: d["uid"])
        if old == new:
            return first_read  # store the first read time
        manager.book.set_calendar(entity, trips)
        return True

    def _report(self) -> None:
        now = dt_util.now()
        long = sorted(e for e, since in self.failing_since.items() if now - since >= CALENDAR_ISSUE_AFTER)
        if long:
            ir.async_create_issue(
                self.manager.hass,
                DOMAIN,
                ISSUE_CALENDAR,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_CALENDAR,
                translation_placeholders={"calendars": ", ".join(long)},
            )
        else:
            ir.async_delete_issue(self.manager.hass, DOMAIN, ISSUE_CALENDAR)


def _own(hass: Any, entity: str) -> bool:
    entry = er.async_get(hass).async_get(entity)
    return entry is not None and entry.platform == DOMAIN
