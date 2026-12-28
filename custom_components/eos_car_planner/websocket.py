"""WebSocket commands for the card."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from functools import wraps
from typing import Any

import voluptuous as vol

from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.components.websocket_api import ActiveConnection
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util

from .const import DOMAIN, MAX_LIST_DAYS, SIGNAL_CHANGED
from .limits import Limit, trip_key
from .manager import TripManager
from .model import SCOPE_ALL, SCOPE_ONE, SCOPES, Occurrence, Trip, TripError, TripInput

CALENDAR = f"calendar.{DOMAIN}_trips"  # access follows the permissions of this entity


def _local_datetime(value: Any) -> datetime:
    """'2026-12-16T07:00': local time of the house, without a zone."""
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError) as err:
        raise vol.Invalid("invalid date and time") from err
    if parsed.tzinfo is not None:
        raise vol.Invalid("expected local time without a time zone")
    return parsed


TRIP_SCHEMA = vol.Schema(
    {
        vol.Required("name"): cv.string,
        vol.Required("departure"): _local_datetime,
        vol.Optional("return", default=None): vol.Any(None, _local_datetime),
        vol.Optional("level", default=None): vol.Any(None, vol.Coerce(float)),
        vol.Optional("days", default=list): [vol.Coerce(int)],
        vol.Optional("until", default=None): vol.Any(None, cv.date),
        vol.Optional("raise_limit", default=False): bool,
        vol.Optional("skip_holidays", default=False): bool,
    }
)
DAY = vol.Any(None, cv.date)


def async_register_commands(hass: HomeAssistant) -> None:
    for command in (
        ws_list, ws_subscribe, ws_save, ws_cancel, ws_restore, ws_drive, ws_retry, ws_set_back, ws_confirm_trips,
    ):
        websocket_api.async_register_command(hass, command)


def _manager(hass: HomeAssistant, connection: ActiveConnection, policy: str) -> TripManager:
    if not connection.user.permissions.check_entity(CALENDAR, policy):
        raise Unauthorized(entity_id=CALENDAR)
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    raise HomeAssistantError("The car planner is not running")


def _check_limits(manager: TripManager, connection: ActiveConnection) -> None:
    """Changing the limits needs control of the limit entities too."""
    for entity_id in manager.limit_entities:
        if not connection.user.permissions.check_entity(entity_id, POLICY_CONTROL):
            raise Unauthorized(entity_id=entity_id)


def _edits(apply: Callable[[TripManager, dict[str, Any]], None]) -> Callable[..., Any]:
    """Run an edit, store it, and turn invalid input into an error the card can translate."""

    @wraps(apply)
    async def handler(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
        manager = _manager(hass, connection, POLICY_CONTROL)
        if msg.get("trip", {}).get("raise_limit"):
            _check_limits(manager, connection)
        try:
            apply(manager, msg)
        except TripError as err:
            connection.send_error(msg["id"], err.key, str(err))
            return
        await manager.async_changed()
        connection.send_result(msg["id"])

    return websocket_api.async_response(handler)


def _stamp(value: datetime | None) -> str | None:
    return value.isoformat(timespec="minutes") if value else None


def _occurrence(manager: TripManager, occ: Occurrence) -> dict[str, Any]:
    return {
        "uid": occ.uid,
        "day": occ.day.isoformat(),
        "name": occ.name,
        "departure": _stamp(occ.departure),
        "return": _stamp(occ.return_),
        "level": occ.level,
        "effective_level": manager.level(occ),
        "limit_state": manager.limits.trip_state(occ),
        "limit": _limit(manager.limits.limit_for(occ)),
        "raise_limit": manager.limits.chosen(occ),
        "raise_at": _raise_at(manager, occ),
        "recurring": occ.recurring,
        "changed": occ.changed,
        "cancelled": occ.cancelled,
        "holiday": occ.holiday,
        "skipped": occ.skipped,
        "source": occ.source,  # the calendar it comes from; None = made in the card
        "source_name": _name(manager, occ.source) if occ.source else None,
        "note": occ.note,
    }


def _name(manager: TripManager, entity_id: str) -> str:
    state = manager.hass.states.get(entity_id)
    return state.name if state else entity_id


def _raise_at(manager: TripManager, occ: Occurrence) -> str | None:
    if manager.limits.trip_state(occ) != "planned":
        return None
    return _stamp(dt_util.as_local(manager.limits.raise_time(occ)).replace(tzinfo=None))


def _limit(limit: Limit | None) -> dict[str, Any] | None:
    return {"level": limit.level, "name": limit.name} if limit else None


def _delivery(manager: TripManager) -> dict[str, Any] | None:
    """With "Send the plan to" EOS or Energiezentrale: does it arrive, or does something else change it?"""
    if (sender := manager.sender) is None:
        return None
    return {
        "target": sender.target,
        "state": sender.state,
        "overwritten": sender.overwritten,
        "retry_at": sender.retry_at.isoformat() if sender.retry_at else None,
        "warning": sender.overwritten is not None,
    }


def _trip(trip: Trip) -> dict[str, Any]:
    first = trip.base_occurrence(trip.departure.date())
    return {
        "name": trip.name,
        "departure": _stamp(first.departure),
        "return": _stamp(first.return_),
        "level": trip.level,
        "days": list(trip.days),
        "until": trip.until.isoformat() if trip.until else None,
        "raise_limit": trip.raise_limit,
        "skip_holidays": trip.skip_holidays,
    }


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/list",
        vol.Required("start"): cv.date,
        vol.Required("end"): cv.date,  # inclusive
    }
)
@callback
def ws_list(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Occurrences from `start` to `end`, the series they belong to, and the limits."""
    manager = _manager(hass, connection, POLICY_READ)
    start: date = msg["start"]
    end: date = msg["end"]
    if not start <= end <= start + timedelta(days=MAX_LIST_DAYS):
        connection.send_error(msg["id"], "invalid_range", f"The range must be 1 to {MAX_LIST_DAYS} days")
        return
    midnight = datetime.min.time()
    found = manager.book.occurrences(
        datetime.combine(start, midnight), datetime.combine(end + timedelta(days=1), midnight), off=True
    )
    connection.send_result(
        msg["id"],
        {
            "occurrences": [_occurrence(manager, occ) for occ in found],
            "trips": {uid: _trip(manager.book.trips[uid]) for uid in {occ.uid for occ in found}},
            "default_level": manager.default_level,
            "limit": _limit(manager.limits.normal),
            "highest_limit": manager.limits.highest,
            "hand_limit": manager.hand_limit,
            "warn": manager.warn,
            "auto_raise": manager.auto_raise,
            "level_presets": manager.level_presets,
            "length_presets": manager.length_presets,
            "raised": manager.limits.describe(),
            "holidays": {"country": manager.holidays.country, "region": manager.holidays.region} if manager.holidays else None,
            "status": manager.status,
            "delivery": _delivery(manager),
            "calendars": [
                {"entity_id": e, "name": _name(manager, e), "state": manager.calendar.state(e)}
                for e in manager.calendars
            ],
            "marker": manager.calendar_marker,
            "can_edit": connection.user.permissions.check_entity(CALENDAR, POLICY_CONTROL),
        },
    )


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def ws_subscribe(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Tell the card when the trips were changed (also from another device, and after a reload)."""
    _manager(hass, connection, POLICY_READ)

    @callback
    def changed() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], {"changed": True}))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_CHANGED, changed)
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save",
        vol.Required("trip"): TRIP_SCHEMA,
        vol.Optional("uid"): str,  # missing = new trip
        vol.Optional("scope", default=SCOPE_ALL): vol.In(SCOPES),
        vol.Optional("day", default=None): DAY,
    }
)
@_edits
def ws_save(manager: TripManager, msg: dict[str, Any]) -> None:
    trip = msg["trip"]
    data = TripInput(
        name=trip["name"],
        departure=trip["departure"],
        return_=trip["return"],
        level=trip["level"],
        days=tuple(trip["days"]),
        until=trip["until"],
        raise_limit=trip["raise_limit"],
        skip_holidays=trip["skip_holidays"],
    )
    if "uid" in msg:
        new_uid = manager.book.edit(msg["uid"], data, msg["scope"], msg["day"])
        if new_uid != msg["uid"]:
            manager.limits.moved(msg["uid"], new_uid, msg["day"])
        if data.raise_limit and (not data.days or msg["scope"] == SCOPE_ONE):
            manager.limits.choose(trip_key(manager.book.find(new_uid, msg["day"])))
    else:
        manager.book.add(data)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/cancel",
        vol.Required("uid"): str,
        vol.Optional("scope", default=SCOPE_ALL): vol.In(SCOPES),
        vol.Optional("day", default=None): DAY,
    }
)
@_edits
def ws_cancel(manager: TripManager, msg: dict[str, Any]) -> None:
    manager.book.cancel(msg["uid"], msg["scope"], msg["day"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/restore",
        vol.Required("uid"): str,
        vol.Required("day"): cv.date,
    }
)
@_edits
def ws_restore(manager: TripManager, msg: dict[str, Any]) -> None:
    manager.book.restore(msg["uid"], msg["day"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/drive",
        vol.Required("uid"): str,
        vol.Required("day"): cv.date,
        vol.Required("drive"): bool,
    }
)
@_edits
def ws_drive(manager: TripManager, msg: dict[str, Any]) -> None:
    """Drive anyway on a public holiday, or skip it again."""
    manager.book.drive(msg["uid"], msg["day"], msg["drive"])


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/confirm_trips"})
@websocket_api.async_response
async def ws_confirm_trips(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """After a loss: the trips are complete again."""
    await _manager(hass, connection, POLICY_CONTROL).async_confirm_trips()
    connection.send_result(msg["id"])


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/retry"})
@websocket_api.async_response
async def ws_retry(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Try to raise the limits again."""
    manager = _manager(hass, connection, POLICY_CONTROL)
    _check_limits(manager, connection)
    await manager.limits.async_retry()
    connection.send_result(msg["id"])


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/set_back"})
@websocket_api.async_response
async def ws_set_back(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Set the limits back now."""
    manager = _manager(hass, connection, POLICY_CONTROL)
    _check_limits(manager, connection)
    await manager.limits.async_set_back()
    connection.send_result(msg["id"])
