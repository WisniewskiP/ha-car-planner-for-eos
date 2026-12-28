"""The values EOS reads, rendered from the real package file eos/car_to_eos.yaml, with its own helpers."""

from datetime import timedelta
from pathlib import Path

import pytest
import yaml
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

PACKAGE = yaml.safe_load((Path(__file__).parent.parent / "eos/car_to_eos.yaml").read_text(encoding="utf-8"))
DEPARTURE = "sensor.car_for_eos_next_departure"
MIN_SOC = "sensor.car_for_eos_min_soc_percentage"
START = "sensor.car_for_eos_charge_start"
OK = "binary_sensor.car_for_eos_car_planner_ok"


@pytest.fixture(autouse=True)
def clock(freezer):
    freezer.move_to("2026-12-16T12:00:00+01:00")  # a Wednesday
    return freezer


@pytest.fixture
def expected_lingering_timers():
    """Templates with now() and the automation keep their timers until Home Assistant stops."""
    return True


@pytest.fixture
async def eos(hass, ws):
    """Planner, helpers and the package; the car is at home."""
    for entity_id, state in {
        "number.my_car_charge_limit": "80",
        "device_tracker.my_car": "home",
        "binary_sensor.my_car_plugged_in": "off",
        "sensor.my_car_battery_level": "42",
    }.items():
        hass.states.async_set(entity_id, state)
    assert await async_setup_component(hass, "persistent_notification", {})
    for domain in ("input_number", "input_datetime"):
        assert await async_setup_component(hass, domain, {domain: PACKAGE[domain]})
    hass.states.async_set("input_number.car_for_eos_max_soc", "90")
    assert await async_setup_component(hass, "template", {"template": PACKAGE["template"]})
    assert await async_setup_component(hass, "automation", {"automation": PACKAGE["automation"]})
    await hass.async_block_till_done()

    def state(entity_id):
        return hass.states.get(entity_id).state

    return state


async def tick(hass, clock, when):
    clock.move_to(when)
    async_fire_time_changed(hass, dt_util.utcnow(), fire_all=True)
    await hass.async_block_till_done()


async def test_no_trips(eos):
    assert eos(OK) == "on"
    assert eos(DEPARTURE) == "2026-12-23T12:00:00+01:00"
    assert eos(MIN_SOC) == "30"


async def test_trip_within_and_beyond_36_hours(hass, eos, ws):
    await ws("save", trip={"name": "Weekend", "departure": "2026-12-19T07:00", "level": 60})
    assert eos(DEPARTURE) == "2026-12-19T07:00:00+01:00"
    assert hass.states.get(DEPARTURE).attributes["trip"] == "Weekend"
    assert eos(MIN_SOC) == "30"
    await ws("save", trip={"name": "Tomorrow", "departure": "2026-12-17T07:00", "level": 60})
    assert (eos(DEPARTURE), eos(MIN_SOC)) == ("2026-12-17T07:00:00+01:00", "60")


async def test_two_trips_and_the_limits(hass, eos, ws):
    await ws("save", trip={"name": "Easy", "departure": "2026-12-16T18:00", "level": 20})
    assert eos(MIN_SOC) == "30"  # a trip never lowers the comfort minimum
    await ws("save", trip={"name": "Far", "departure": "2026-12-17T08:00", "level": 95})
    assert (eos(DEPARTURE), eos(MIN_SOC)) == ("2026-12-16T18:00:00+01:00", "80")
    hass.states.async_set("number.my_car_charge_limit", "100")
    await hass.async_block_till_done()
    assert eos(MIN_SOC) == "90"


async def test_helpers_and_car_values(hass, eos):
    """The file works as it is: its helpers have the names and start values its templates use."""
    assert eos("input_number.car_for_eos_departure_soc") == "80.0"
    assert eos("input_datetime.car_for_eos_departure_time") == "07:00:00"
    # a restart must not undo a raised maximum; without a stored value the helper starts at its minimum
    maximum = PACKAGE["input_number"]["car_for_eos_max_soc"]
    assert "initial" not in maximum and maximum["min"] == 80
    assert eos("sensor.car_for_eos_soc_factor") == "0.42"
    assert eos("sensor.car_for_eos_max_soc_percentage") == "80"  # the car's limit is the lower one
    hass.states.async_remove("number.my_car_charge_limit")  # a car without a limit entity
    await hass.async_block_till_done()
    assert eos("sensor.car_for_eos_max_soc_percentage") == "90"


async def test_plugged_in_counts_as_home(hass, eos):
    hass.states.async_set("device_tracker.my_car", "not_home")
    hass.states.async_set("binary_sensor.my_car_plugged_in", "on")
    await hass.async_block_till_done()
    assert eos(START) == "2026-12-16T11:50:00+01:00"


async def test_charge_start(hass, eos, ws, clock):
    assert eos(START) == "2026-12-16T11:50:00+01:00"
    hass.states.async_set("device_tracker.my_car", "not_home")
    await hass.async_block_till_done()
    assert eos(START) == "2026-12-16T18:00:00+01:00"  # the usual time
    await ws("save", trip={"name": "A", "departure": "2026-12-16T11:00", "return": "2026-12-17T15:30"})
    assert eos(START) == "2026-12-17T15:30:00+01:00"
    await tick(hass, clock, "2026-12-17T20:00:00+01:00")  # late
    assert eos(START) == "2026-12-17T21:00:00+01:00"
    await ws("save", trip={"name": "B", "departure": "2026-12-17T19:00", "return": "2026-12-19T12:00"})
    await ws("save", trip={"name": "C", "departure": "2026-12-18T12:00"})
    assert eos(START) == "2026-12-17T21:00:00+01:00"  # never after the deadline


async def test_fallback_when_the_planner_is_gone(hass, eos, ws, entry, clock):
    await ws("save", trip={"name": "Weekend", "departure": "2026-12-19T09:00", "level": 50})
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert eos(OK) == "off"
    assert (eos(DEPARTURE), eos(MIN_SOC)) == ("2026-12-17T07:00:00+01:00", "80")
    assert hass.states.get(DEPARTURE).attributes["trip"] == "fallback"
    # a removed entity reads as "unknown", like "no trips": still the fallback
    er.async_get(hass).async_remove("sensor.eos_car_planner_next_departure")
    hass.states.async_remove("sensor.eos_car_planner_next_departure")
    await hass.async_block_till_done()
    assert eos(OK) == "off"
    # and the user hears about it
    await tick(hass, clock, dt_util.utcnow() + timedelta(minutes=11))
    from homeassistant.components import persistent_notification

    notices = persistent_notification._async_get_or_create_notifications(hass)
    assert "car_for_eos_car_planner" in notices
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert eos(OK) == "on"
    assert "car_for_eos_car_planner" not in notices


async def test_fallback_when_trips_are_lost(hass, eos, ws, entry, hass_storage):
    await ws("save", trip={"name": "Weekend", "departure": "2026-12-19T09:00"})
    assert await hass.config_entries.async_unload(entry.entry_id)
    hass_storage.pop("eos_car_planner.trips")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert (eos(OK), eos(DEPARTURE)) == ("off", "2026-12-17T07:00:00+01:00")
    hass.states.async_set("input_number.car_for_eos_max_soc", "100")
    hass.states.async_set("number.my_car_charge_limit", "100")
    await hass.async_block_till_done()
    # trips entered again count too, before they are confirmed: whatever charges earlier and more
    await ws("save", trip={"name": "Early", "departure": "2026-12-17T05:00", "level": 85})
    assert (eos(OK), eos(DEPARTURE), eos(MIN_SOC)) == ("off", "2026-12-17T05:00:00+01:00", "85")
