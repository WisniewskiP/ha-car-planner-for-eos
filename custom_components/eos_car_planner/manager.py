"""Keeps the trips, stores them and works out what the car needs."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, time
import logging
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_HOME, STATE_ON
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ARRIVAL_TIME,
    CONF_AUTO_RAISE,
    CONF_CALENDAR_MARKER,
    CONF_CALENDARS,
    CONF_CAR_LIMIT_ENTITY,
    CONF_COUNTRY,
    CONF_DEFAULT_LEVEL_ENTITY,
    CONF_EOS_CAR,
    CONF_EOS_URL,
    CONF_EZ_DEPARTURE,
    CONF_EZ_LEVEL,
    CONF_EZ_SCHEDULE,
    CONF_FALLBACK_TIME,
    CONF_HAND_LIMIT,
    CONF_HOME_ENTITY,
    CONF_INITIALIZED,
    CONF_LENGTH_PRESETS,
    CONF_LEVEL_PRESETS,
    CONF_MAX_LEVEL_ENTITY,
    CONF_MIN_LEVEL,
    CONF_OUTPUT,
    CONF_PLUGGED_ENTITY,
    CONF_REGION,
    CONF_WARN,
    DEFAULT_ARRIVAL_TIME,
    DEFAULT_CALENDAR_MARKER,
    DEFAULT_FALLBACK_TIME,
    DEFAULT_LENGTH_PRESETS,
    DEFAULT_LEVEL_PRESETS,
    DEFAULT_MIN_LEVEL,
    DOMAIN,
    FALLBACK_LEVEL,
    LOOKAHEAD,
    MIN_HOME_TIME,
    OUTPUT_EOS,
    OUTPUT_EZ,
    OUTPUT_SENSORS,
    SIGNAL_CHANGED,
    STATUS_OK,
    STATUS_TRIPS_LOST,
    STORAGE_KEY,
    STORAGE_VERSION,
    WARN_AHEAD,
    WINDOW,
)
from .calendar_source import CalendarReader
from .calendar_trips import clean_marker
from .goal import Settings
from .limits import LimitControl
from .model import Holiday, Occurrence, Plan, Trip, TripBook, make_plan, no_holiday
from .presets import parse_lengths, parse_levels
from .outputs import ISSUE_CONFLICT, ISSUE_FAILED, ISSUE_GOAL_LIST, EosSender, EzSender, Sender
from .public_holidays import PublicHolidays

_LOGGER = logging.getLogger(__name__)


class TripManager:
    """Owns the trips of the config entry."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.holidays: PublicHolidays | None = None
        self.book = TripBook()
        self.status = STATUS_OK
        self.plan = Plan()
        self.limits = LimitControl(self)
        self.calendar = CalendarReader(self)
        self._step_waiting = False
        self.sender: Sender | None = None
        if self.output == OUTPUT_EOS:
            self.sender = EosSender(self, self._option(CONF_EOS_URL), self._option(CONF_EOS_CAR))
        elif self.output == OUTPUT_EZ:
            self.sender = EzSender(
                self, self._option(CONF_EZ_SCHEDULE), self._option(CONF_EZ_DEPARTURE), self._option(CONF_EZ_LEVEL)
            )
        self._send_waiting = False
        self.over_limit: list[Occurrence] = []
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY, atomic_writes=True)
        self._listeners: list[Callable[[], None]] = []

    # ---- start and storage ----

    async def async_start(self) -> None:
        for issue in (ISSUE_CONFLICT, ISSUE_FAILED, ISSUE_GOAL_LIST):  # a new start, maybe with other settings
            ir.async_delete_issue(self.hass, DOMAIN, issue)
        await self._async_load_holidays()
        self.book = TripBook(holiday=self._holiday)
        data = await self._store.async_load()
        if data is not None:
            self._load(data)
        elif self.entry.data.get(CONF_INITIALIZED):
            # The file was there before and is gone or unreadable. "No trips" would silently leave the car
            # uncharged, so report it; the EOS package then uses its fallback. It stays like that, also over
            # restarts, until the user says that the trips are complete again (`async_confirm_trips`).
            self.status = STATUS_TRIPS_LOST
        else:
            await self.async_save()
            self.hass.config_entries.async_update_entry(self.entry, data={**self.entry.data, CONF_INITIALIZED: True})
        if self.status == STATUS_OK:
            ir.async_delete_issue(self.hass, DOMAIN, STATUS_TRIPS_LOST)
        else:
            _LOGGER.error("The stored trips were missing or unreadable; EOS uses its fallback until they are confirmed")
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                STATUS_TRIPS_LOST,
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key=STATUS_TRIPS_LOST,
            )
        self.refresh()

        self.entry.async_on_unload(async_track_time_change(self.hass, self._on_time, second=0))
        if self.calendars:
            self.entry.async_on_unload(async_track_time_change(self.hass, self._on_calendar_time, second=30))
            self.entry.async_create_background_task(self.hass, self._async_read_calendars(), "eos_car_planner calendars")
        watched = [e for e in (self.default_level_entity, *self.limit_entities, *self.presence_entities) if e]
        if watched:
            self.entry.async_on_unload(async_track_state_change_event(self.hass, watched, self._on_time))

    async def _async_load_holidays(self) -> None:
        if not (country := self.country):
            return
        try:
            # the import executor, like Home Assistant's own holiday integrations: the library is not thread-safe
            self.holidays = await self.hass.async_add_import_executor_job(
                PublicHolidays, country, self.region, self.hass.config.language
            )
        except NotImplementedError as err:  # no holidays means no skipped trip: the car is charged
            _LOGGER.error("No public holidays for %s, %s: %s", country, self.region, err)

    @property
    def _holiday(self) -> Holiday:
        return self.holidays.name if self.holidays else no_holiday

    def _load(self, data: dict[str, Any]) -> None:
        self.book = TripBook([Trip.from_dict(item) for item in data["trips"]], self._holiday)
        self.limits.load(data.get("limits", {}))
        self.calendar.load(data.get("calendars", {}))
        if data.get("lost"):
            self.status = STATUS_TRIPS_LOST

    async def async_save(self) -> None:
        await self._store.async_save(
            {
                "lost": self.status == STATUS_TRIPS_LOST,  # reading a calendar also saves: that brings no trips back
                "trips": [trip.as_dict() for trip in self.book.own],
                "limits": self.limits.as_dict(),
                "calendars": self.calendar.as_dict(),
            }
        )

    async def async_set_back_for_good(self) -> None:
        """When the integration is removed."""
        if data := await self._store.async_load():
            self._load(data)
            if self.limits.records:
                await self.limits.async_set_back()
                self._tell_what_is_left()

    def _tell_what_is_left(self) -> None:
        """A limit that could not be set back: nobody tries again. A repair issue would go with the integration."""
        german = self.hass.config.language.startswith("de")
        left = [
            f"- {self.limits.name(e)} (`{e}`): {r['previous']:g} %"
            for e, r in self.limits.records.items()
            if (value := self.limits.value(e)) is None or abs(value - r["set"]) >= 0.01
        ]
        if not left:
            return
        persistent_notification.async_create(
            self.hass,
            (
                "Car Planner for EOS wurde entfernt, konnte aber eine angehobene Ladegrenze nicht zurücksetzen. "
                "Bitte von Hand einstellen:\n\n"
                if german
                else "Car Planner for EOS was removed, but could not set a raised charge limit back. "
                "Please set it by hand:\n\n"
            )
            + "\n".join(left),
            title="Ladegrenze noch angehoben" if german else "Charge limit still raised",
            notification_id=f"{DOMAIN}_limits_left",
        )

    async def async_changed(self) -> None:
        """Store and publish after an edit."""
        await self.async_save()
        self.refresh(trips_changed=True)

    async def async_confirm_trips(self) -> None:
        """The user says: after the loss, the trips are complete again (or there are none). Ends the fallback."""
        self.status = STATUS_OK
        ir.async_delete_issue(self.hass, DOMAIN, STATUS_TRIPS_LOST)
        await self.async_changed()

    # ---- settings ----

    def _option(self, key: str) -> Any:
        return self.entry.options.get(key, self.entry.data.get(key))

    @property
    def country(self) -> str | None:
        """Home Assistant's own country until the user chooses one."""
        for settings in (self.entry.options, self.entry.data):
            if CONF_COUNTRY in settings:
                return settings[CONF_COUNTRY]
        return self.hass.config.country

    @property
    def region(self) -> str | None:
        """None = not chosen yet: only nationwide holidays are known."""
        return self._option(CONF_REGION)

    @property
    def default_level_entity(self) -> str | None:
        return self._option(CONF_DEFAULT_LEVEL_ENTITY)

    @property
    def car_limit_entity(self) -> str | None:
        return self._option(CONF_CAR_LIMIT_ENTITY)

    @property
    def limit_entities(self) -> list[str]:
        """The car's limit and the planner's own maximum; the lower one counts."""
        both = (self.car_limit_entity, self._option(CONF_MAX_LEVEL_ENTITY))
        return list(dict.fromkeys(e for e in both if e))

    @property
    def level_presets(self) -> list[int]:
        """Buttons for the charge level in the trip dialog."""
        try:
            return parse_levels(self._option_or(CONF_LEVEL_PRESETS, DEFAULT_LEVEL_PRESETS))
        except ValueError:  # the settings refuse it; only an old or edited entry gets here
            return parse_levels(DEFAULT_LEVEL_PRESETS)

    @property
    def length_presets(self) -> list[int]:
        """Buttons for the trip length in the trip dialog, in minutes."""
        try:
            return parse_lengths(self._option_or(CONF_LENGTH_PRESETS, DEFAULT_LENGTH_PRESETS))
        except ValueError:
            return parse_lengths(DEFAULT_LENGTH_PRESETS)

    def _option_or(self, key: str, default: str) -> str:
        """An emptied field stays empty (no buttons); a missing one gets the default."""
        for settings in (self.entry.options, self.entry.data):
            if key in settings:
                return settings[key] or ""
        return default

    @property
    def calendars(self) -> list[str]:
        """The calendars to read trips from."""
        return list(self._option(CONF_CALENDARS) or [])

    @property
    def calendar_marker(self) -> str:
        return clean_marker(self._option(CONF_CALENDAR_MARKER)) or DEFAULT_CALENDAR_MARKER

    @property
    def output(self) -> str:
        return self._option(CONF_OUTPUT) or OUTPUT_SENSORS

    @property
    def presence_entities(self) -> list[str]:
        if self.output != OUTPUT_EOS:
            return []
        return [e for e in (self._option(CONF_HOME_ENTITY), self._option(CONF_PLUGGED_ENTITY)) if e]

    @property
    def ok(self) -> bool:
        """False: the trips are not known, the fallback is used."""
        return self.status == STATUS_OK

    @property
    def home(self) -> bool:
        """At home or plugged in, so it may charge now. Unknown counts as home: rather charge too early."""
        entities = self.presence_entities
        if not entities:
            return True
        known = False
        for entity_id in entities:
            state = self.hass.states.get(entity_id)
            if state is None or state.state in ("unknown", "unavailable"):
                continue
            known = True
            if state.state in (STATE_HOME, STATE_ON, "true"):
                return True
            try:
                if float(state.state) > 0:  # e.g. a cable state 0/1
                    return True
            except ValueError:
                pass
        return not known

    @property
    def goal_settings(self) -> Settings:
        limit = self.limits._lowest({e: self.limits.value(e) for e in self.limit_entities})  # as they are now
        minimum = self._option(CONF_MIN_LEVEL)
        return Settings(
            minimum=DEFAULT_MIN_LEVEL if minimum is None else float(minimum),  # 0 % is allowed
            maximum=limit.level if limit else 100.0,
            default_level=self.default_level,
            fallback_time=time.fromisoformat(self._option(CONF_FALLBACK_TIME) or DEFAULT_FALLBACK_TIME),
            arrival_time=time.fromisoformat(self._option(CONF_ARRIVAL_TIME) or DEFAULT_ARRIVAL_TIME),
        )

    @property
    def warn(self) -> bool:
        return self._option(CONF_WARN) is not False

    @property
    def hand_limit(self) -> float | None:
        """The limit set in the car's app. The planner cannot read or change it; the card marks trips above it."""
        return self._option(CONF_HAND_LIMIT)

    @property
    def auto_raise(self) -> bool:
        return bool(self._option(CONF_AUTO_RAISE)) and self.car_limit_entity is not None

    @property
    def default_level(self) -> float:
        level = self.limits.value(self.default_level_entity) if self.default_level_entity else None
        return FALLBACK_LEVEL if level is None else level

    def level(self, occ: Occurrence) -> float:
        return self.default_level if occ.level is None else occ.level

    # ---- plan ----

    @callback
    def _on_time(self, _: Any) -> None:
        self.refresh()

    @callback
    def _on_calendar_time(self, now: datetime) -> None:
        if self.calendar.due(now):
            self.entry.async_create_background_task(self.hass, self._async_read_calendars(), "eos_car_planner calendars")

    async def _async_read_calendars(self) -> None:
        if await self.calendar.async_read():
            await self.async_save()
            self.refresh(trips_changed=True)

    @callback
    def refresh(self, trips_changed: bool = False) -> None:
        now = dt_util.now()
        self.plan = make_plan(
            self.book, now, dt_util.get_default_time_zone(), self.default_level, WINDOW, MIN_HOME_TIME, LOOKAHEAD,
            self.limits.base_limit(),
        )
        self.async_publish(trips_changed)
        if not self._step_waiting:  # one waiting step is enough: it looks at the newest state
            self._step_waiting = True
            self.entry.async_create_background_task(self.hass, self._async_limits(), "eos_car_planner limits")
        if self.sender and not self._send_waiting:
            self._send_waiting = True
            self.entry.async_create_background_task(self.hass, self._async_send(), "eos_car_planner send")

    async def _async_limits(self) -> None:
        self._step_waiting = False
        await self.limits.async_step()

    async def _async_send(self) -> None:
        self._send_waiting = False
        if self.sender:
            await self.sender.async_step()

    @callback
    def async_publish(self, trips_changed: bool = False) -> None:
        """Update the entities and cards."""
        local_now = dt_util.now().replace(tzinfo=None)
        self.over_limit = [
            occ
            for occ in self.book.occurrences(local_now, local_now + WARN_AHEAD)
            if self.warn and self.limits.trip_state(occ) == "over"
        ]
        for listener in list(self._listeners):
            listener()
        if trips_changed:
            async_dispatcher_send(self.hass, SIGNAL_CHANGED)

    @callback
    def async_listen(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Call `listener` on every refresh."""
        self._listeners.append(listener)

        @callback
        def stop() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return stop

    def occurrences(self, start: datetime, end: datetime) -> list[Occurrence]:
        """Occurrences departing in [start, end), given as aware times."""
        return self.book.occurrences(
            dt_util.as_local(start).replace(tzinfo=None), dt_util.as_local(end).replace(tzinfo=None)
        )


type EosCarPlannerConfigEntry = ConfigEntry[TripManager]
