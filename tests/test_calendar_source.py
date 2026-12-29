"""Trips read from Home Assistant calendars, inside Home Assistant.

A fake `calendar.get_events` service stands in for the calendar integration, so a test can change the events or
make the calendar fail.
"""

import asyncio
from datetime import timedelta

import pytest
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.eos_car_planner.const import DOMAIN, STORAGE_KEY

DEPARTURE = "sensor.eos_car_planner_next_departure"
LEVEL = "sensor.eos_car_planner_needed_charge_level"
FAMILY = "calendar.family"
WORK = "calendar.work"
NOW = "2026-12-16T12:00:00+01:00"  # a Wednesday


@pytest.fixture(autouse=True)
def clock(freezer):
    freezer.move_to(NOW)
    return freezer


class FakeCalendars:
    """Call `async_start` first: the calendar component would replace the service when the planner loads it."""

    def __init__(self, hass):
        self.hass = hass
        self.events = {FAMILY: [], WORK: []}
        self.failing: set[str] = set()
        self.hanging: set[str] = set()
        self.clock = None  # only for `hanging`
        self.calls = 0

        async def get_events(call):
            self.calls += 1
            entity = call.data["entity_id"]
            entity = entity[0] if isinstance(entity, list) else entity
            if entity in self.hanging:
                self.clock.tick(61)  # the loop's clock is frozen too
                await asyncio.Event().wait()
            if entity in self.failing:
                raise HomeAssistantError("CalDAV server not reachable")
            return {entity: {"events": self.events[entity]}}

        self._service = get_events

    async def async_start(self):
        hass = self.hass
        assert await async_setup_component(hass, "calendar", {})
        hass.services.async_register("calendar", "get_events", self._service, supports_response=SupportsResponse.ONLY)
        for entity, name in ((FAMILY, "Family"), (WORK, "Work")):
            hass.states.async_set(entity, "off", {"friendly_name": name})


@pytest.fixture
async def calendars(hass):
    fake = FakeCalendars(hass)
    await fake.async_start()
    return fake


@pytest.fixture
def entry(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Car Planner for EOS",
        data={"calendars": [FAMILY, WORK], "calendar_marker": "Car"},
    )
    entry.add_to_hass(hass)
    return entry


def event(start, end, description="Car: 85", summary="Munich"):
    return {"start": start, "end": end, "summary": summary, "description": description}


async def tick(hass, freezer, minutes=1):
    for _ in range(minutes):
        freezer.tick(timedelta(minutes=1))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done(wait_background_tasks=True)


async def setup(hass, entry, berlin=None):
    await hass.config.async_set_time_zone("Europe/Berlin")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)


async def listing(hass, hass_ws_client, start="2026-12-14", end="2026-12-31"):
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/list", "start": start, "end": end})
    answer = await client.receive_json()
    await client.close()
    return answer["result"]


async def test_events_become_trips(hass, entry, calendars, hass_ws_client):
    calendars.events[FAMILY] = [
        event("2026-12-17T07:00:00+01:00", "2026-12-17T15:00:00+01:00", "Car: 85 %"),
        event("2026-12-18T09:00:00+01:00", "2026-12-18T10:00:00+01:00", "Dentist"),  # not marked
    ]
    calendars.events[WORK] = [event("2026-12-19", "2026-12-20", "car:+", "Hamburg")]
    await setup(hass, entry)
    assert hass.states.get(DEPARTURE).state == "2026-12-17T06:00:00+00:00"
    assert hass.states.get(DEPARTURE).attributes["calendars"] == {FAMILY: "ok", WORK: "ok"}
    assert hass.states.get(LEVEL).state == "85.0"

    result = await listing(hass, hass_ws_client)
    rows = [(o["name"], o["departure"], o["level"], o["source"], o["source_name"], o["raise_limit"])
            for o in result["occurrences"]]
    assert rows == [
        ("Munich", "2026-12-17T07:00", 85, FAMILY, "Family", False),
        ("Hamburg", "2026-12-19T07:00", None, WORK, "Work", True),  # all day: the fallback time
    ]
    assert result["marker"] == "Car"
    assert [c["state"] for c in result["calendars"]] == ["ok", "ok"]


async def test_calendar_trips_are_read_only(hass, entry, calendars, hass_ws_client):
    calendars.events[FAMILY] = [event("2026-12-17T07:00:00+01:00", "2026-12-17T15:00:00+01:00")]
    await setup(hass, entry)
    uid = (await listing(hass, hass_ws_client))["occurrences"][0]["uid"]
    client = await hass_ws_client(hass)
    for command in (
        {"type": f"{DOMAIN}/cancel", "uid": uid},
        {"type": f"{DOMAIN}/save", "uid": uid, "trip": {"name": "x", "departure": "2026-12-17T08:00"}},
    ):
        await client.send_json_auto_id(command)
        answer = await client.receive_json()
        assert answer["error"]["code"] == "calendar_trip"
    await client.close()


async def test_changes_in_the_calendar_follow(hass, entry, calendars, freezer):
    calendars.events[FAMILY] = [event("2026-12-17T07:00:00+01:00", "2026-12-17T15:00:00+01:00")]
    await setup(hass, entry)
    assert hass.states.get(DEPARTURE).state == "2026-12-17T06:00:00+00:00"
    calendars.events[FAMILY] = [event("2026-12-17T08:30:00+01:00", "2026-12-17T15:00:00+01:00", "Car: 70")]
    await tick(hass, freezer, 5)  # read every 5 minutes
    assert hass.states.get(DEPARTURE).state == "2026-12-17T07:30:00+00:00"
    assert hass.states.get(LEVEL).state == "70.0"
    calendars.events[FAMILY] = []  # deleted in the calendar
    await tick(hass, freezer, 5)
    assert hass.states.get(DEPARTURE).state == "unknown"
    assert hass.states.get(DEPARTURE).attributes["status"] == "ok"


async def test_unreachable_calendar_keeps_its_trips(hass, entry, calendars, freezer):
    calendars.events[FAMILY] = [event("2026-12-17T07:00:00+01:00", "2026-12-17T15:00:00+01:00")]
    await setup(hass, entry)
    calendars.failing.add(FAMILY)
    calendars.events[FAMILY] = []
    await tick(hass, freezer, 5)
    state = hass.states.get(DEPARTURE)
    assert state.state == "2026-12-17T06:00:00+00:00"  # still there
    assert state.attributes["calendars"][FAMILY] == "failing"
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, "calendar_unreachable") is None  # not yet
    calls = calendars.calls
    await tick(hass, freezer, 30)
    assert calendars.calls - calls >= 30 * 2 - 5  # tried every minute (both calendars)
    issue = issues.async_get_issue(DOMAIN, "calendar_unreachable")
    assert issue.translation_placeholders == {"calendars": FAMILY}
    reader = entry.runtime_data.calendar  # (no WebSocket here: its token expired with the clock jump)
    assert [reader.state(FAMILY), reader.state(WORK)] == ["failing", "ok"]
    calendars.failing.clear()
    await tick(hass, freezer)
    assert issues.async_get_issue(DOMAIN, "calendar_unreachable") is None
    assert hass.states.get(DEPARTURE).state == "unknown"  # now it is known to be deleted


async def test_last_known_trips_survive_a_restart(hass, entry, calendars, hass_storage):
    calendars.events[FAMILY] = [event("2026-12-17T07:00:00+01:00", "2026-12-17T15:00:00+01:00")]
    await setup(hass, entry)
    stored = hass_storage[STORAGE_KEY]["data"]
    assert stored["trips"] == []  # calendar trips are not the planner's own
    assert [t["source"] for t in stored["calendars"][FAMILY]["trips"]] == [FAMILY]
    assert await hass.config_entries.async_unload(entry.entry_id)
    calendars.failing.add(FAMILY)  # e.g. CalDAV not up yet after a restart
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(DEPARTURE).state == "2026-12-17T06:00:00+00:00"
    assert hass.states.get(DEPARTURE).attributes["calendars"][FAMILY] == "failing"


async def test_own_trips_and_calendar_trips_together(hass, entry, calendars, hass_ws_client, hass_storage):
    calendars.events[FAMILY] = [event("2026-12-18T07:00:00+01:00", "2026-12-18T15:00:00+01:00")]
    await setup(hass, entry)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {"type": f"{DOMAIN}/save", "trip": {"name": "Office", "departure": "2026-12-17T07:00"}}
    )
    assert (await client.receive_json())["success"]
    await client.close()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(DEPARTURE).state == "2026-12-17T06:00:00+00:00"
    stored = hass_storage[STORAGE_KEY]["data"]
    assert [t["name"] for t in stored["trips"]] == ["Office"]
    assert len(stored["calendars"][FAMILY]["trips"]) == 1


async def test_lost_trips_stay_reported_with_calendars(hass, entry, calendars, hass_ws_client, hass_storage):
    """The calendars are stored too: that must not turn the lost trips into "no trips"."""
    hass.config_entries.async_update_entry(entry, data={**entry.data, "initialized": True})
    calendars.events[FAMILY] = [event("2026-12-18T07:00:00+01:00", "2026-12-18T15:00:00+01:00")]
    await setup(hass, entry)
    issues = ir.async_get(hass)
    for _ in range(2):  # also after a restart
        assert hass.states.get(DEPARTURE).attributes["status"] == "trips_lost"
        assert issues.async_get_issue(DOMAIN, "trips_lost")
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    # someone with calendar trips only confirms it with the button
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/confirm_trips"})
    assert (await client.receive_json())["success"]
    await client.close()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(DEPARTURE).attributes["status"] == "ok"
    assert issues.async_get_issue(DOMAIN, "trips_lost") is None
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(DEPARTURE).attributes["status"] == "ok"


async def test_a_hanging_calendar_does_not_block_the_others(hass, entry, calendars, clock):
    calendars.clock = clock
    calendars.hanging.add(FAMILY)
    calendars.events[WORK] = [event("2026-12-17T07:00:00+01:00", "2026-12-17T15:00:00+01:00")]
    await setup(hass, entry)
    state = hass.states.get(DEPARTURE)
    assert state.attributes["calendars"] == {FAMILY: "failing", WORK: "ok"}
    assert state.state == "2026-12-17T06:00:00+00:00"


async def test_marker_word_and_removed_calendar(hass, calendars):
    calendars.events[FAMILY] = [event("2026-12-17T07:00:00+01:00", "2026-12-17T15:00:00+01:00", "Auto: 60")]
    entry = MockConfigEntry(domain=DOMAIN, data={"calendars": [FAMILY], "calendar_marker": "Auto:"})
    entry.add_to_hass(hass)
    await setup(hass, entry)
    assert hass.states.get(LEVEL).state == "60.0"
    hass.config_entries.async_update_entry(entry, options={"calendars": None})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(DEPARTURE).state == "unknown"
    assert "calendars" not in hass.states.get(DEPARTURE).attributes


async def test_calendars_need_a_marker_word(hass, calendars):
    """There is no default word: without one, no event would ever be a trip, and nobody would notice."""
    settings = {"warn": True, "auto_raise": False}
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    suggested = {str(k): (k.description or {}).get("suggested_value") for k in result["data_schema"].schema}
    assert suggested["calendar_marker"] is None
    for word in ({}, {"calendar_marker": ""}, {"calendar_marker": " : "}):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**settings, "calendars": [FAMILY], **word}
        )
        assert result["errors"] == {"calendar_marker": "calendar_marker_needed"}
    done = await hass.config_entries.flow.async_configure(result["flow_id"], settings)  # no calendars: no word needed
    assert done["type"] == "create_entry"


async def test_options_flow_takes_calendars(hass, entry, calendars):
    await setup(hass, entry)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    bad = await hass.config_entries.options.async_configure(
        result["flow_id"], {"warn": True, "auto_raise": False, "calendars": [FAMILY], "calendar_marker": "Car: 80"}
    )
    assert bad["errors"] == {"calendar_marker": "invalid_calendar_marker"}
    done = await hass.config_entries.options.async_configure(
        result["flow_id"], {"warn": True, "auto_raise": False, "calendars": [FAMILY], "calendar_marker": "Auto"}
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert done["data"]["calendars"] == [FAMILY]
    assert entry.runtime_data.calendar_marker == "Auto"
