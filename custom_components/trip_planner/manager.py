"""Keeps the trips, stores them and works out what the car needs."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_DEFAULT_LEVEL_ENTITY,
    CONF_INITIALIZED,
    CONF_LIMIT_ENTITIES,
    DOMAIN,
    FALLBACK_LEVEL,
    LOOKAHEAD,
    MIN_HOME_TIME,
    STATUS_OK,
    STATUS_TRIPS_LOST,
    STORAGE_KEY,
    STORAGE_VERSION,
    WARN_AHEAD,
    WINDOW,
)
from .model import Occurrence, Plan, Trip, TripBook, make_plan

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Limit:
    """The lowest charge limit that is known right now."""

    level: float
    entity_id: str
    name: str


class TripManager:
    """Owns the trips of the config entry."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.book = TripBook()
        self.status = STATUS_OK
        self.plan = Plan()
        self.over_limit: list[Occurrence] = []
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY, atomic_writes=True)
        self._listeners: list[tuple[Callable[[], None], bool]] = []

    # ---- start and storage ----

    async def async_start(self) -> None:
        data = await self._store.async_load()
        if data is not None:
            self.book = TripBook([Trip.from_dict(item) for item in data["trips"]])
            ir.async_delete_issue(self.hass, DOMAIN, STATUS_TRIPS_LOST)
        elif self.entry.data.get(CONF_INITIALIZED):
            # The file was there before and is gone or unreadable. "No trips" would silently leave the car
            # uncharged, so report it; the EOS package then uses its fallback.
            self.status = STATUS_TRIPS_LOST
            _LOGGER.error("The stored trips are missing or unreadable; EOS uses its fallback until a trip is saved")
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                STATUS_TRIPS_LOST,
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key=STATUS_TRIPS_LOST,
            )
        else:
            await self._async_save()
            self.hass.config_entries.async_update_entry(self.entry, data={**self.entry.data, CONF_INITIALIZED: True})
        self.refresh()

        self.entry.async_on_unload(async_track_time_change(self.hass, self._on_time, second=0))
        watched = [e for e in (self.default_level_entity, *self.limit_entities) if e]
        if watched:
            self.entry.async_on_unload(async_track_state_change_event(self.hass, watched, self._on_time))

    async def _async_save(self) -> None:
        await self._store.async_save({"trips": [trip.as_dict() for trip in self.book.trips.values()]})

    async def async_changed(self) -> None:
        """Store and publish after an edit."""
        await self._async_save()
        if self.status != STATUS_OK:
            self.status = STATUS_OK
            ir.async_delete_issue(self.hass, DOMAIN, STATUS_TRIPS_LOST)
        self.refresh(trips_changed=True)

    # ---- settings ----

    def _option(self, key: str) -> Any:
        return self.entry.options.get(key, self.entry.data.get(key))

    @property
    def default_level_entity(self) -> str | None:
        return self._option(CONF_DEFAULT_LEVEL_ENTITY)

    @property
    def limit_entities(self) -> list[str]:
        return self._option(CONF_LIMIT_ENTITIES) or []

    def _number(self, entity_id: str | None) -> float | None:
        state = self.hass.states.get(entity_id) if entity_id else None
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        try:
            return float(state.state)
        except ValueError:
            return None

    @property
    def default_level(self) -> float:
        level = self._number(self.default_level_entity)
        return FALLBACK_LEVEL if level is None else level

    @property
    def limit(self) -> Limit | None:
        known = [(level, e) for e in self.limit_entities if (level := self._number(e)) is not None]
        if not known:
            return None
        level, entity_id = min(known, key=lambda item: item[0])
        state = self.hass.states.get(entity_id)
        return Limit(level, entity_id, state.name if state else entity_id)

    def level(self, occ: Occurrence) -> float:
        return self.default_level if occ.level is None else occ.level

    def exceeds_limit(self, occ: Occurrence) -> bool:
        return (limit := self.limit) is not None and self.level(occ) > limit.level

    # ---- plan ----

    @callback
    def _on_time(self, _: Any) -> None:
        self.refresh()

    @callback
    def refresh(self, trips_changed: bool = False) -> None:
        now = dt_util.now()
        self.plan = make_plan(
            self.book, now, dt_util.get_default_time_zone(), self.default_level, WINDOW, MIN_HOME_TIME, LOOKAHEAD
        )
        local_now = now.replace(tzinfo=None)
        self.over_limit = [o for o in self.book.occurrences(local_now, local_now + WARN_AHEAD) if self.exceeds_limit(o)]
        for listener, only_trips in list(self._listeners):
            if trips_changed or not only_trips:
                listener()

    @callback
    def async_listen(self, listener: Callable[[], None], *, only_trips: bool = False) -> CALLBACK_TYPE:
        """Call `listener` on every refresh, or only after edits."""
        item = (listener, only_trips)
        self._listeners.append(item)

        @callback
        def stop() -> None:
            if item in self._listeners:
                self._listeners.remove(item)

        return stop

    def occurrences(self, start: datetime, end: datetime) -> list[Occurrence]:
        """Occurrences departing in [start, end), given as aware times."""
        return self.book.occurrences(
            dt_util.as_local(start).replace(tzinfo=None), dt_util.as_local(end).replace(tzinfo=None)
        )


type TripPlannerConfigEntry = ConfigEntry[TripManager]
