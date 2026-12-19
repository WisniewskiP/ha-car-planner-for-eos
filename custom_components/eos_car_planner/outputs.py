"""Hand the charging goal on: to EOS directly, or to EOS Energiezentrale.

Only one of them, chosen in the settings ("Send the plan to"). With "Home Assistant sensors" (the default) nothing
here runs and the planner writes nowhere; the EOS package reads the sensors instead.

Both work as a control loop: every minute, compare what the other side has with what it should have, write only the
difference and check it. Two writers on the same car would overwrite each other for ever, so a value that changes
back behind our back three times within an hour stops the sending until the integration is reloaded.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

import aiohttp

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .const import DOMAIN, WINDOW
from .goal import eos_goal, ez_goal

if TYPE_CHECKING:
    from .manager import TripManager

_LOGGER = logging.getLogger(__name__)

TIMEOUT = aiohttp.ClientTimeout(total=15)
CONFLICT_COUNT = 3
CONFLICT_SPAN = timedelta(hours=1)
REPORT_AFTER = timedelta(minutes=15)  # a failure shorter than this is only logged
START_TOLERANCE = timedelta(minutes=15)
BEYOND_HORIZON = timedelta(days=3)  # a deadline further ahead than this means "no trip"  # EOS plans every 15 min: a charge start moving by less is not rewritten

STATE_WAITING = "waiting"
STATE_OK = "ok"
STATE_FAILED = "failed"
STATE_CONFLICT = "conflict"
STATE_GOAL_LIST = "goal_list"
STATES = [STATE_WAITING, STATE_OK, STATE_FAILED, STATE_CONFLICT, STATE_GOAL_LIST]

ISSUE_FAILED = "delivery_failed"
ISSUE_CONFLICT = "delivery_conflict"
ISSUE_GOAL_LIST = "energiezentrale_goal_list"


class DeliveryError(Exception):
    """The goal could not be delivered; the text is for the log and the status entity."""


def _instant(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    parsed = dt_util.parse_datetime(value)
    return parsed if parsed is not None and parsed.tzinfo is not None else None


class Sender:
    """Common part: state, conflicts, repairs."""

    target = ""

    def __init__(self, manager: TripManager) -> None:
        self.manager = manager
        self.hass = manager.hass
        self.state = STATE_WAITING
        self.detail: str | None = None
        self.last_ok: datetime | None = None
        self.goal: dict[str, Any] | None = None  # what we want now
        self.confirmed: dict[str, Any] | None = None  # what the other side was last seen to have, as we wanted
        self.fallback = False
        self._overwritten: list[datetime] = []
        self._failing_since: datetime | None = None
        self._lock = asyncio.Lock()

    def desired(self, now: datetime) -> dict[str, Any]:
        raise NotImplementedError

    def same(self, key: str, have: Any, want: Any, now: datetime) -> bool:
        raise NotImplementedError

    async def deliver(self, want: dict[str, Any], now: datetime) -> None:
        raise NotImplementedError

    async def async_step(self) -> None:
        if self._lock.locked():
            return  # the running step looks at the newest plan anyway
        async with self._lock:
            if self.state == STATE_CONFLICT:
                return
            now = dt_util.now()
            want = self.desired(now)
            self.goal = want
            try:
                await self.deliver(want, now)
            except DeliveryError as err:
                self._failed(str(err), now)
            else:
                if self.state not in (STATE_CONFLICT, STATE_GOAL_LIST):
                    self._ok(now)
            self.manager.async_publish()

    def foreign(self, have: dict[str, Any], want: dict[str, Any], now: datetime) -> bool:
        """Something else changed a value we had delivered and still want."""
        if self.confirmed is None:
            return False
        for key, value in want.items():
            if key in self.confirmed and self.same(key, self.confirmed[key], value, now):
                if not self.same(key, have.get(key), value, now):
                    return True
        return False

    def note_overwritten(self, now: datetime) -> None:
        self._overwritten = [t for t in self._overwritten if now - t < CONFLICT_SPAN] + [now]
        _LOGGER.warning("The car's charging goal in %s was changed by something else", self.target)
        if len(self._overwritten) >= CONFLICT_COUNT:
            self.state, self.detail = STATE_CONFLICT, "overwritten"
            _LOGGER.error("Stopped sending the charging goal to %s: something else keeps changing it", self.target)
            ir.async_create_issue(
                self.hass, DOMAIN, ISSUE_CONFLICT, is_fixable=False, severity=ir.IssueSeverity.ERROR,
                translation_key=f"{ISSUE_CONFLICT}_{self.target}",
            )

    def _ok(self, now: datetime) -> None:
        if self.state == STATE_FAILED:
            _LOGGER.info("The charging goal reaches %s again", self.target)
        self.state, self.detail, self.last_ok, self._failing_since = STATE_OK, None, now, None
        ir.async_delete_issue(self.hass, DOMAIN, ISSUE_FAILED)
        ir.async_delete_issue(self.hass, DOMAIN, ISSUE_GOAL_LIST)

    def _failed(self, detail: str, now: datetime) -> None:
        if self.state != STATE_FAILED or self.detail != detail:
            _LOGGER.warning("The charging goal could not be sent to %s: %s", self.target, detail)
        self.state, self.detail = STATE_FAILED, detail
        self._failing_since = self._failing_since or now
        if now - self._failing_since >= REPORT_AFTER:
            ir.async_create_issue(
                self.hass, DOMAIN, ISSUE_FAILED, is_fixable=False, severity=ir.IssueSeverity.ERROR,
                translation_key=f"{ISSUE_FAILED}_{self.target}", translation_placeholders={"detail": detail},
            )

    def as_attributes(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "detail": self.detail,
            "goal": self.goal,
            "fallback": self.fallback,
            "last_ok": self.last_ok.isoformat() if self.last_ok else None,
        }


class EosSender(Sender):
    """Writes the four values of EOS's car device: `PUT /v1/config/devices/electric_vehicles/<car>/<key>`.

    EOS's Home Assistant adapter must no longer map these four keys (`config_entity_ids`), or it writes them back
    before every run.
    """

    target = "eos"
    LEVELS = ("min_soc_percentage", "max_soc_percentage")
    TIMES = ("min_soc_deadline_datetime", "charge_start_datetime")

    def __init__(self, manager: TripManager, url: str, car: str) -> None:
        super().__init__(manager)
        self.url = f"{url.rstrip('/')}/v1/config/devices/electric_vehicles/{car}"

    def desired(self, now: datetime) -> dict[str, Any]:
        goal = eos_goal(
            self.manager.plan, self.manager.ok, now, dt_util.get_default_time_zone(), self.manager.goal_settings,
            self.manager.home, WINDOW,
        )
        self.fallback = goal.fallback
        return {
            "min_soc_percentage": goal.min_level,
            "max_soc_percentage": goal.max_level,
            "min_soc_deadline_datetime": goal.deadline.isoformat(),
            "charge_start_datetime": goal.charge_start.isoformat(),
        }

    def same(self, key: str, have: Any, want: Any, now: datetime) -> bool:
        if key in self.LEVELS:
            try:
                return have is not None and float(have) == float(want)
            except (TypeError, ValueError):
                return False
        have_at, want_at = _instant(have), _instant(want)
        if have_at is None or want_at is None:
            return have_at is want_at
        if key == "charge_start_datetime":
            # a moment already reached is no limit for EOS: no need to write a new one every minute
            return (have_at <= now and want_at <= now) or abs(have_at - want_at) < START_TOLERANCE
        if have_at > now + BEYOND_HORIZON and want_at > now + BEYOND_HORIZON:
            return True  # "no trip": a week ahead, moving with the clock; EOS plans 48 h at most
        return have_at == want_at

    async def _request(self, method: str, url: str, value: Any = None) -> Any:
        session = async_get_clientsession(self.hass)
        try:
            async with session.request(
                method, url, json=value if method == "PUT" else None, timeout=TIMEOUT
            ) as response:
                if response.status == 404:
                    raise DeliveryError("car_missing")
                if response.status >= 400:
                    raise DeliveryError(f"http_{response.status}")
                return await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise DeliveryError("unreachable") from err
        except ValueError as err:
            raise DeliveryError("bad_answer") from err

    async def _read(self) -> dict[str, Any]:
        have = await self._request("GET", self.url)
        if not isinstance(have, dict):
            raise DeliveryError("bad_answer")
        return have

    async def deliver(self, want: dict[str, Any], now: datetime) -> None:
        have = await self._read()
        if self.foreign(have, want, now):
            self.note_overwritten(now)
            if self.state == STATE_CONFLICT:
                return
        differing = [key for key in want if not self.same(key, have.get(key), want[key], now)]
        for key in differing:
            await self._request("PUT", f"{self.url}/{key}", want[key])
        if differing:
            have = await self._read()
            if any(not self.same(key, have.get(key), want[key], now) for key in want):
                raise DeliveryError("not_confirmed")
        self.confirmed = dict(want)


class EzSender(Sender):
    """Sets Energiezentrale's single goal: schedule (select), one-time departure (text), target level (number).

    These entities are unavailable once a goal list has been saved in Energiezentrale's panel; then nothing can be
    sent until the list is removed there.
    """

    target = "energiezentrale"

    def __init__(self, manager: TripManager, schedule: str, departure: str, level: str) -> None:
        super().__init__(manager)
        self.entities = {"schedule": schedule, "departure": departure, "level": level}
        self._written: dict[str, Any] | None = None

    def desired(self, now: datetime) -> dict[str, Any]:
        goal = ez_goal(
            self.manager.plan, self.manager.ok, now, dt_util.get_default_time_zone(), self.manager.goal_settings
        )
        self.fallback = goal.fallback
        if goal.departure is None:
            return {"schedule": "off"}
        # the order is the order of writing: Energiezentrale refuses "once" without a valid departure
        return {"departure": goal.departure.isoformat(), "level": goal.level, "schedule": "once"}

    def same(self, key: str, have: Any, want: Any, now: datetime) -> bool:
        if key == "departure":
            have_at, want_at = _instant(have), _instant(want)
            return have_at is not None and have_at == want_at
        if key == "level":
            try:
                return have is not None and float(have) == float(want)
            except (TypeError, ValueError):
                return False
        return have == want

    def _read(self) -> dict[str, Any] | None:
        """The current values; None while the single goal is unavailable."""
        states = {key: self.hass.states.get(entity_id) for key, entity_id in self.entities.items()}
        if any(state is None for state in states.values()):
            raise DeliveryError("entity_missing")
        unavailable = [s.entity_id for s in states.values() if s.state == STATE_UNAVAILABLE]
        if unavailable:
            if self.state != STATE_GOAL_LIST:
                _LOGGER.error(
                    "Energiezentrale's single goal is unavailable (%s); probably a goal list was saved in its panel",
                    ", ".join(unavailable),
                )
                ir.async_create_issue(
                    self.hass, DOMAIN, ISSUE_GOAL_LIST, is_fixable=False, severity=ir.IssueSeverity.ERROR,
                    translation_key=ISSUE_GOAL_LIST,
                )
            self.state, self.detail = STATE_GOAL_LIST, "unavailable"
            return None
        if self.state == STATE_GOAL_LIST:
            self.state = STATE_WAITING
        return {key: None if s.state == STATE_UNKNOWN else s.state for key, s in states.items()}

    async def _write(self, key: str, value: Any) -> None:
        entity_id = self.entities[key]
        service = {
            "schedule": ("select", "select_option", {"option": value}),
            "departure": ("text", "set_value", {"value": value}),
            "level": ("number", "set_value", {"value": value}),
        }[key]
        try:
            await self.hass.services.async_call(
                service[0], service[1], {"entity_id": entity_id, **service[2]}, blocking=True
            )
        except (HomeAssistantError, ValueError) as err:
            raise DeliveryError(f"refused_{key}") from err

    async def deliver(self, want: dict[str, Any], now: datetime) -> None:
        have = self._read()
        if have is None:
            return
        if self.foreign(have, want, now):
            self.note_overwritten(now)
            if self.state == STATE_CONFLICT:
                return
        differing = [key for key in want if not self.same(key, have.get(key), want[key], now)]
        if not differing:
            self.confirmed, self._written = dict(want), None
            return
        # Energiezentrale takes a change over in its own time: it is checked a minute later
        unconfirmed = self._written == want
        for key in differing:
            await self._write(key, want[key])
        self._written = dict(want)
        if unconfirmed:
            raise DeliveryError("not_confirmed")
