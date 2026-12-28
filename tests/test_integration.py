"""The planner inside Home Assistant: setup, commands, entities, restart."""

import asyncio

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.eos_car_planner.const import CARD_URL, DOMAIN, STORAGE_KEY

DEPARTURE = "sensor.eos_car_planner_next_departure"
LEVEL = "sensor.eos_car_planner_needed_charge_level"
RETURN = "sensor.eos_car_planner_expected_return"
LIMIT = "binary_sensor.eos_car_planner_charge_limit_too_low"
CALENDAR = "calendar.eos_car_planner_trips"

NOW = "2026-12-16T12:00:00+01:00"  # a Wednesday
OFFICE = {"name": "Office", "departure": "2026-12-16T07:00", "return": "2026-12-16T17:00", "days": [2]}


@pytest.fixture(autouse=True)
def clock(freezer):
    freezer.move_to(NOW)
    return freezer


async def listed(ws, start="2026-12-16", end="2027-01-06"):
    result = (await ws("list", start=start, end=end))["result"]
    return result, [(o["departure"], o["changed"], o["cancelled"]) for o in result["occurrences"]]


async def test_config_flow(hass, hass_client):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"warn": True, "auto_raise": False})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert hass.states.get(DEPARTURE).state == "unknown"
    assert hass.states.get(DEPARTURE).attributes["status"] == "ok"
    again = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert (again["type"], again["reason"]) == (FlowResultType.ABORT, "single_instance_allowed")
    # the card is served by the integration
    response = await (await hass_client()).get(CARD_URL)
    assert response.status == 200
    assert "javascript" in response.headers["Content-Type"]


async def test_options_can_clear_the_limits(hass, entry):
    hass.states.async_set("input_number.car_for_eos_max_soc", "70")
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.runtime_data.limits.normal.level == 70
    result = await hass.config_entries.options.async_init(entry.entry_id)
    refused = await hass.config_entries.options.async_configure(result["flow_id"], {"warn": True, "auto_raise": True})
    assert refused["errors"] == {"auto_raise": "car_limit_needed"}
    await hass.config_entries.options.async_configure(result["flow_id"], {"warn": True, "auto_raise": False})
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.limits.normal is None


async def test_create_edit_cancel(hass, ws):
    assert (await ws("save", trip=OFFICE))["success"]
    result, rows = await listed(ws)
    assert [r[0] for r in rows] == [
        "2026-12-16T07:00", "2026-12-23T07:00", "2026-12-30T07:00", "2027-01-06T07:00",
    ]
    uid = result["occurrences"][0]["uid"]
    assert result["trips"][uid]["days"] == [2]
    assert hass.states.get(DEPARTURE).state == "2026-12-23T06:00:00+00:00"

    one = {"name": "Office", "departure": "2026-12-23T09:00", "return": "2026-12-23T17:00"}
    assert (await ws("save", uid=uid, scope="one", day="2026-12-23", trip=one))["success"]
    assert (await ws("cancel", uid=uid, scope="one", day="2026-12-30"))["success"]
    _, rows = await listed(ws, "2026-12-17")
    assert rows == [
        ("2026-12-23T09:00", True, False), ("2026-12-30T07:00", False, True), ("2027-01-06T07:00", False, False),
    ]
    assert hass.states.get(DEPARTURE).state == "2026-12-23T08:00:00+00:00"

    assert (await ws("restore", uid=uid, day="2026-12-30"))["success"]
    assert (await ws("cancel", uid=uid, scope="following", day="2027-01-06"))["success"]
    _, rows = await listed(ws, "2026-12-17", "2027-12-31")
    assert [r[0] for r in rows] == ["2026-12-23T09:00", "2026-12-30T07:00"]

    assert (await ws("cancel", uid=uid))["success"]
    assert (await listed(ws))[1] == []
    assert hass.states.get(DEPARTURE).state == "unknown"


async def test_errors_change_nothing(ws):
    bad = {**OFFICE, "return": "2026-12-16T06:00"}
    answer = await ws("save", trip=bad)
    assert (answer["success"], answer["error"]["code"]) == (False, "return_before_departure")
    assert (await ws("cancel", uid="nope"))["error"]["code"] == "not_found"
    assert (await ws("list", start="2026-12-16", end="2026-12-15"))["error"]["code"] == "invalid_range"
    with_zone = {**OFFICE, "departure": "2026-12-16T07:00+01:00"}
    assert (await ws("save", trip=with_zone))["error"]["code"] == "invalid_format"
    assert (await listed(ws))[1] == []


async def test_read_only_user(ws, hass_read_only_user, hass, hass_ws_client, hass_read_only_access_token):
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id({"type": "eos_car_planner/list", "start": "2026-12-16", "end": "2026-12-17"})
    assert (await client.receive_json())["result"]["can_edit"] is False
    await client.send_json_auto_id({"type": "eos_car_planner/save", "trip": OFFICE})
    assert (await client.receive_json())["error"]["code"] == "unauthorized"


async def test_other_cards_are_told_about_changes(hass, ws, hass_ws_client):
    other = await hass_ws_client(hass)
    await other.send_json_auto_id({"type": "eos_car_planner/subscribe"})
    assert (await other.receive_json())["success"]
    await ws("save", trip=OFFICE)
    assert (await other.receive_json())["event"] == {"changed": True}


async def test_levels_limit_and_warning(hass, ws):
    hass.states.async_set("input_number.car_for_eos_departure_soc", "70")
    hass.states.async_set("number.my_car_charge_limit", "80", {"friendly_name": "Charge limit"})
    await ws("save", trip={"name": "Easy", "departure": "2026-12-16T18:00"})
    assert float(hass.states.get(LEVEL).state) == 70
    assert hass.states.get(LIMIT).state == "off"
    await ws("save", trip={"name": "Far", "departure": "2026-12-17T08:00", "level": 95})
    level = hass.states.get(LEVEL)
    assert float(level.state) == 80  # up to the limit; Far itself needs more
    assert level.attributes["decisive_trip"]["name"] == "Far"
    assert hass.states.get(LIMIT).state == "on"
    result, _ = await listed(ws)
    assert [o["limit_state"] for o in result["occurrences"]] == [None, "over"]
    assert result["limit"] == {"level": 80, "name": "Charge limit"}
    hass.states.async_set("number.my_car_charge_limit", "100")
    await hass.async_block_till_done()
    assert hass.states.get(LIMIT).state == "off"
    hass.states.async_set("number.my_car_charge_limit", "unavailable")
    await hass.async_block_till_done()
    assert hass.states.get(LIMIT).state == "off"


async def test_moves_on_at_departure_time(hass, ws, clock):
    await ws("save", trip={"name": "A", "departure": "2026-12-16T12:30", "return": "2026-12-16T14:00"})
    await ws("save", trip={"name": "B", "departure": "2026-12-18T07:00"})
    assert hass.states.get(DEPARTURE).attributes["trip"] == "A"
    clock.move_to("2026-12-16T12:30:00+01:00")
    async_fire_time_changed(hass, dt_util.utcnow(), fire_all=True)
    await hass.async_block_till_done()
    assert hass.states.get(DEPARTURE).attributes["trip"] == "B"
    back = hass.states.get(RETURN)
    assert (back.state, back.attributes["under_way"]) == ("2026-12-16T13:00:00+00:00", True)


async def test_calendar(hass, ws, hass_client):
    await ws("save", trip=OFFICE)
    uid = (await listed(ws))[0]["occurrences"][0]["uid"]
    await ws("cancel", uid=uid, scope="one", day="2026-12-23")
    http = await hass_client()
    response = await http.get(f"/api/calendars/{CALENDAR}?start=2026-12-16T13:00:00Z&end=2027-01-01T00:00:00Z")
    events = await response.json()
    # today's trip is still under way at 14:00; the cancelled one is not shown
    assert [e["start"]["dateTime"] for e in events] == ["2026-12-16T07:00:00+01:00", "2026-12-30T07:00:00+01:00"]
    assert events[0]["rrule"] == "FREQ=WEEKLY;BYDAY=WE"
    assert hass.states.get(CALENDAR).state == "on"


async def test_restart_keeps_everything(hass, ws, entry, hass_storage):
    await ws("save", trip=OFFICE)
    uid = (await listed(ws))[0]["occurrences"][0]["uid"]
    await ws("cancel", uid=uid, scope="one", day="2026-12-23")
    before = await listed(ws)
    assert len(hass_storage[STORAGE_KEY]["data"]["trips"]) == 1  # written at once, not only at shutdown
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert hass.states.get(DEPARTURE).state == "unavailable"
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert await listed(ws) == before
    assert hass.states.get(DEPARTURE).state == "2026-12-30T06:00:00+00:00"


async def test_lost_trips_are_reported_not_taken_for_no_trips(hass, ws, entry, hass_storage):
    await ws("save", trip=OFFICE)
    assert await hass.config_entries.async_unload(entry.entry_id)
    del hass_storage[STORAGE_KEY]
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(DEPARTURE).attributes["status"] == "trips_lost"
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, "trips_lost")
    await ws("save", trip=OFFICE)  # one trip is not all of them
    assert hass.states.get(DEPARTURE).attributes["status"] == "trips_lost"
    assert issues.async_get_issue(DOMAIN, "trips_lost")
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(DEPARTURE).attributes["status"] == "trips_lost"
    assert (await ws("confirm_trips"))["success"]
    assert hass.states.get(DEPARTURE).attributes["status"] == "ok"
    assert issues.async_get_issue(DOMAIN, "trips_lost") is None


async def test_the_card_hears_of_changes_after_a_reload(hass, ws, entry, hass_ws_client):
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "eos_car_planner/subscribe"})
    assert (await client.receive_json())["success"]
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await ws("save", trip=OFFICE)
    message = await asyncio.wait_for(client.receive_json(), 2)
    assert message["event"] == {"changed": True}


async def test_a_departed_trip_gets_a_later_return(hass, ws):
    trip = {"name": "Out", "departure": "2020-01-01T07:00", "return": "2020-01-01T17:00"}
    await ws("save", trip=trip)
    listed_ = (await ws("list", start="2020-01-01", end="2020-01-02"))["result"]["occurrences"]
    assert (await ws("save", uid=listed_[0]["uid"], trip={**trip, "return": "2020-01-01T21:00"}))["success"]


async def test_unreadable_trip_stops_the_setup(hass, entry, hass_storage):
    """Better the fallback than half of the trips."""
    hass_storage[STORAGE_KEY] = {"version": 1, "minor_version": 1, "key": STORAGE_KEY, "data": {"trips": [{"uid": "x"}]}}
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR


async def test_translations_match():
    import json
    from pathlib import Path

    base = Path(__file__).parent.parent / "custom_components/eos_car_planner"
    load = lambda name: json.loads((base / name).read_text(encoding="utf-8"))  # noqa: E731

    def keys(node, path=""):
        return {path} if isinstance(node, str) else {k for n, v in node.items() for k in keys(v, f"{path}/{n}")}

    assert load("strings.json") == load("translations/en.json")
    assert keys(load("translations/de.json")) == keys(load("strings.json"))


async def test_versions_match():
    import json
    from pathlib import Path

    from custom_components.eos_car_planner.const import VERSION

    manifest = Path(__file__).parent.parent / "custom_components/eos_car_planner/manifest.json"
    assert json.loads(manifest.read_text())["version"] == VERSION


async def test_entry_from_before_the_rename(hass, entry, hass_storage, berlin):
    """0.7.0 was "EOS Car Planner": trips, entity ids and an own title stay, the visible name changes."""
    hass.config_entries.async_update_entry(entry, title="EOS Car Planner")
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, entry.entry_id)}, name="EOS Car Planner"
    )
    er.async_get(hass).async_get_or_create(
        "sensor", DOMAIN, f"{entry.entry_id}_next_departure", config_entry=entry, device_id=device.id,
        suggested_object_id="eos_car_planner_next_departure",
    )
    trip = {
        "uid": "abc", "name": "Office", "departure": "2026-12-16T07:00", "duration_min": 600, "level": None,
        "days": [2], "until": None, "raise_limit": False, "skip_holidays": True, "exceptions": {},
    }
    hass_storage[STORAGE_KEY] = {"version": 1, "minor_version": 1, "key": STORAGE_KEY, "data": {"trips": [trip]}}
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.title == "Car Planner for EOS"
    assert dr.async_get(hass).async_get(device.id).name == "Car Planner for EOS"
    assert hass.states.get(DEPARTURE).state == "2026-12-23T06:00:00+00:00"
    for entity_id in (LEVEL, RETURN, LIMIT, CALENDAR):
        assert hass.states.get(entity_id), entity_id
    assert not [s.entity_id for s in hass.states.async_all() if "for_eos" in s.entity_id]
    hass.config_entries.async_update_entry(entry, title="Our car")
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert entry.title == "Our car"


async def test_new_install_name_and_ids(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"warn": True, "auto_raise": False})
    await hass.async_block_till_done()
    assert result["title"] == "Car Planner for EOS"
    for entity_id in (DEPARTURE, LEVEL, RETURN, LIMIT, CALENDAR):
        assert hass.states.get(entity_id).attributes["friendly_name"].startswith("Car Planner for EOS"), entity_id
