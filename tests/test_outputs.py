"""Sending the plan to EOS directly or to EOS Energiezentrale ("Send the plan to")."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import aiohttp
import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import ServiceCall
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

from custom_components.eos_car_planner.const import DOMAIN, STATUS_TRIPS_LOST
from custom_components.eos_car_planner.goal import Settings, eos_goal, ez_goal, fallback_departure
from custom_components.eos_car_planner.model import Occurrence, Plan

BERLIN = ZoneInfo("Europe/Berlin")
NOW = "2026-12-16T12:00:00+01:00"  # a Wednesday
EOS = "http://eos.test:8503"
CARS = f"{EOS}/v1/config/devices/electric_vehicles"
CAR = f"{CARS}/my_car"
KEYS = ("min_soc_percentage", "max_soc_percentage", "min_soc_deadline_datetime", "charge_start_datetime")
DELIVERY = "sensor.eos_car_planner_delivery"
LIMITS = {
    "default_level_entity": "input_number.car_for_eos_departure_soc",
    "car_limit_entity": "number.my_car_charge_limit",
    "max_level_entity": "input_number.car_for_eos_max_soc",
}
TOMORROW = {"name": "Hamburg", "departure": "2026-12-17T07:00", "return": "2026-12-17T19:00", "level": 85}
SETTINGS = Settings(
    minimum=30, maximum=90, default_level=80, fallback_time=time(7), arrival_time=time(18)
)


def at(text: str) -> datetime:
    return datetime.fromisoformat(text)


def occ(name: str, departure: str, return_: str | None = None) -> Occurrence:
    dep = datetime.fromisoformat(departure)
    return Occurrence("u", dep.date(), name, dep, datetime.fromisoformat(return_) if return_ else None, None, False)


@pytest.fixture(autouse=True)
def clock(freezer):
    freezer.move_to(NOW)
    return freezer


# ---- the goal, pure ----


def test_goal_trip_within_36_hours():
    plan = Plan(next=occ("Hamburg", "2026-12-17T07:00"), needed_level=85)
    goal = eos_goal(plan, True, at(NOW), BERLIN, SETTINGS, True, timedelta(hours=36))
    assert goal.deadline.isoformat() == "2026-12-17T07:00:00+01:00"
    assert (goal.min_level, goal.max_level, goal.fallback, goal.trip) == (85, 90, False, "Hamburg")
    assert goal.charge_start.isoformat() == "2026-12-16T11:50:00+01:00"  # home: now


def test_goal_trip_later_or_none_keeps_only_the_minimum():
    later = Plan(next=occ("Far", "2026-12-20T07:00"), needed_level=85)
    goal = eos_goal(later, True, at(NOW), BERLIN, SETTINGS, True, timedelta(hours=36))
    assert (goal.min_level, goal.deadline.isoformat()) == (30, "2026-12-20T07:00:00+01:00")
    goal = eos_goal(Plan(), True, at(NOW), BERLIN, SETTINGS, True, timedelta(hours=36))
    assert (goal.min_level, goal.deadline.isoformat(), goal.trip) == (30, "2026-12-23T12:00:00+01:00", None)


def test_goal_level_between_minimum_and_maximum():
    low = Plan(next=occ("Shop", "2026-12-16T18:00"), needed_level=20)
    assert eos_goal(low, True, at(NOW), BERLIN, SETTINGS, True, timedelta(hours=36)).min_level == 30
    high = Plan(next=occ("Far", "2026-12-16T18:00"), needed_level=100)
    assert eos_goal(high, True, at(NOW), BERLIN, SETTINGS, True, timedelta(hours=36)).min_level == 90


def test_goal_fallback_every_day_at_the_set_time():
    goal = eos_goal(Plan(), False, at(NOW), BERLIN, SETTINGS, True, timedelta(hours=36))
    assert goal.deadline.isoformat() == "2026-12-17T07:00:00+01:00"
    assert (goal.min_level, goal.fallback, goal.trip) == (80, True, None)
    assert fallback_departure(at("2026-12-17T06:59:00+01:00"), BERLIN, time(7)).isoformat() == "2026-12-17T07:00:00+01:00"
    assert fallback_departure(at("2027-03-27T08:00:00+01:00"), BERLIN, time(7)).isoformat() == "2027-03-28T07:00:00+02:00"


def test_goal_charge_start_while_away():
    away = Plan(
        next=occ("Office", "2026-12-23T07:00"), needed_level=80,
        under_way=occ("Hamburg", "2026-12-16T07:00", "2026-12-16T15:00"),
    )
    goal = eos_goal(away, True, at(NOW), BERLIN, SETTINGS, False, timedelta(hours=36))
    assert goal.charge_start.isoformat() == "2026-12-16T15:00:00+01:00"  # the planned return
    goal = eos_goal(Plan(), True, at(NOW), BERLIN, SETTINGS, False, timedelta(hours=36))
    assert goal.charge_start.isoformat() == "2026-12-16T18:00:00+01:00"  # the usual return
    late = at("2026-12-16T19:00:00+01:00")
    goal = eos_goal(Plan(), True, late, BERLIN, SETTINGS, False, timedelta(hours=36))
    assert goal.charge_start.isoformat() == "2026-12-16T20:00:00+01:00"  # past: in an hour
    soon = Plan(next=occ("Night", "2026-12-16T17:00"), needed_level=50)
    goal = eos_goal(soon, True, at(NOW), BERLIN, SETTINGS, False, timedelta(hours=36))
    assert goal.charge_start.isoformat() == "2026-12-16T13:00:00+01:00"  # not before the departure


def test_ez_goal():
    plan = Plan(next=occ("Hamburg", "2026-12-17T07:00"), needed_level=95)
    goal = ez_goal(plan, True, at(NOW), BERLIN, SETTINGS)
    assert (goal.departure.isoformat(), goal.level) == ("2026-12-17T07:00:00+01:00", 90)  # capped by the limit
    assert ez_goal(Plan(), True, at(NOW), BERLIN, SETTINGS).departure is None
    goal = ez_goal(Plan(), False, at(NOW), BERLIN, SETTINGS)
    assert (goal.departure.isoformat(), goal.level, goal.fallback) == ("2026-12-17T07:00:00+01:00", 80, True)


# ---- EOS directly ----


class FakeEos:
    """The car device of EOS: GET it, PUT one key."""

    def __init__(self, aioclient_mock) -> None:
        self.car = {
            "device_id": "my_car", "min_soc_percentage": 50, "max_soc_percentage": 80,
            "min_soc_deadline_datetime": "2026-12-23T07:00:00+01:00", "charge_start_datetime": None,
        }
        self.puts: list[tuple[str, object]] = []
        self.down = False
        aioclient_mock.get(CARS, json={"my_car": self.car})
        aioclient_mock.get(CAR, side_effect=self.get)
        for key in KEYS:
            aioclient_mock.put(f"{CAR}/{key}", side_effect=self.put)

    async def get(self, method, url, data):
        if self.down:
            return AiohttpClientMockResponse(method, url, exc=aiohttp.ClientConnectionError())
        return AiohttpClientMockResponse(method, url, json=dict(self.car))

    async def put(self, method, url, data):
        key = url.path.rsplit("/", 1)[1]
        self.car[key] = data
        self.puts.append((key, data))
        return AiohttpClientMockResponse(method, url, json={})


@pytest.fixture
def fake_eos(aioclient_mock):
    return FakeEos(aioclient_mock)


@pytest.fixture
def entry(hass) -> MockConfigEntry:
    """Overrides conftest's: the planner sends to EOS."""
    hass.states.async_set("input_number.car_for_eos_max_soc", "90")
    hass.states.async_set("number.my_car_charge_limit", "100")
    entry = MockConfigEntry(
        domain=DOMAIN, title="Car Planner for EOS",
        data={**LIMITS, "output": "eos", "eos_url": EOS, "eos_car": "my_car"},
    )
    entry.add_to_hass(hass)
    return entry


async def minute(hass, clock, n: int = 1):
    for _ in range(n):
        clock.tick(60)
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)


async def test_eos_gets_the_goal(hass, fake_eos, ws):
    await hass.async_block_till_done(wait_background_tasks=True)
    # no trip: a deadline beyond EOS's horizon is as good as any other, so the old one stays
    assert fake_eos.car["min_soc_deadline_datetime"] == "2026-12-23T07:00:00+01:00"
    assert (fake_eos.car["min_soc_percentage"], fake_eos.car["max_soc_percentage"]) == (30, 90)
    assert fake_eos.car["charge_start_datetime"] == "2026-12-16T11:50:00+01:00"
    assert hass.states.get(DELIVERY).state == "ok"

    assert (await ws("save", trip=TOMORROW))["success"]
    await hass.async_block_till_done(wait_background_tasks=True)
    assert fake_eos.car["min_soc_deadline_datetime"] == "2026-12-17T07:00:00+01:00"
    assert fake_eos.car["min_soc_percentage"] == 85
    attributes = hass.states.get(DELIVERY).attributes
    assert (attributes["target"], attributes["fallback"]) == ("eos", False)



async def test_eos_writes_only_differences(hass, fake_eos, ws, clock):
    await hass.async_block_till_done(wait_background_tasks=True)
    fake_eos.puts.clear()
    await minute(hass, clock, 5)
    assert fake_eos.puts == []


async def test_eos_fallback_when_the_trips_are_lost(hass, fake_eos, ws, entry):
    await hass.async_block_till_done(wait_background_tasks=True)
    manager = entry.runtime_data
    manager.status = STATUS_TRIPS_LOST
    manager.refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert fake_eos.car["min_soc_deadline_datetime"] == "2026-12-17T07:00:00+01:00"
    assert fake_eos.car["min_soc_percentage"] == 80
    assert hass.states.get(DELIVERY).attributes["fallback"] is True


async def test_eos_another_writer_stops_the_sending(hass, fake_eos, ws, clock):
    await hass.async_block_till_done(wait_background_tasks=True)
    for _ in range(3):
        fake_eos.car["min_soc_percentage"] = 55  # e.g. EOS's adapter writes its value back
        await minute(hass, clock)
    assert hass.states.get(DELIVERY).state == "conflict"
    assert ir.async_get(hass).async_get_issue(DOMAIN, "delivery_conflict")
    fake_eos.car["min_soc_percentage"] = 55
    fake_eos.puts.clear()
    await minute(hass, clock, 2)
    assert fake_eos.puts == []  # stopped


async def test_eos_unreachable(hass, fake_eos, ws, clock):
    await hass.async_block_till_done(wait_background_tasks=True)
    fake_eos.down = True
    await minute(hass, clock)
    state = hass.states.get(DELIVERY)
    assert (state.state, state.attributes["detail"]) == ("failed", "unreachable")
    assert not ir.async_get(hass).async_get_issue(DOMAIN, "delivery_failed")  # not yet
    await minute(hass, clock, 15)
    assert ir.async_get(hass).async_get_issue(DOMAIN, "delivery_failed")
    fake_eos.down = False
    await minute(hass, clock)
    assert hass.states.get(DELIVERY).state == "ok"
    assert not ir.async_get(hass).async_get_issue(DOMAIN, "delivery_failed")


async def test_eos_presence(hass, fake_eos, ws, entry, clock):
    await hass.async_block_till_done(wait_background_tasks=True)
    hass.config_entries.async_update_entry(
        entry, options={**entry.data, "home_entity": "device_tracker.car", "arrival_time": "18:00:00"}
    )
    hass.states.async_set("device_tracker.car", "not_home")
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert fake_eos.car["charge_start_datetime"] == "2026-12-16T18:00:00+01:00"
    hass.states.async_set("device_tracker.car", "home")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert fake_eos.car["charge_start_datetime"] == "2026-12-16T11:50:00+01:00"


# ---- Energiezentrale ----

EZ = {"select": "select.ez_schedule", "text": "text.ez_departure", "number": "number.ez_target_soc"}


@pytest.fixture
def ez(hass):
    """Energiezentrale's single goal, as plain states with its three services. Records the writes."""
    hass.states.async_set(EZ["select"], "off", {"options": ["off", "once", "weekly"]})
    hass.states.async_set(EZ["text"], "")
    hass.states.async_set(EZ["number"], "80")
    writes = []

    def handler(field):
        async def handle(call: ServiceCall) -> None:
            entity_id = call.data["entity_id"]
            if isinstance(entity_id, list):
                entity_id = entity_id[0]
            value = call.data[field]
            if entity_id == EZ["select"] and value == "once" and not hass.states.get(EZ["text"]).state:
                raise ServiceValidationError("once needs a departure")
            writes.append((entity_id, value))
            hass.states.async_set(entity_id, str(value), hass.states.get(entity_id).attributes)
        return handle

    hass.services.async_register("select", "select_option", handler("option"))
    hass.services.async_register("text", "set_value", handler("value"))
    hass.services.async_register("number", "set_value", handler("value"))
    return writes


@pytest.fixture
def ez_entry(hass) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, title="Car Planner for EOS",
        data={
            **LIMITS, "output": "energiezentrale",
            "ez_schedule_entity": EZ["select"], "ez_departure_entity": EZ["text"], "ez_level_entity": EZ["number"],
        },
    )
    entry.add_to_hass(hass)
    return entry


async def test_energiezentrale_gets_the_goal(hass, ez, ez_entry, berlin, clock, hass_ws_client):
    assert await hass.config_entries.async_setup(ez_entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert ez == []  # no trip and already "off"
    manager = ez_entry.runtime_data
    from custom_components.eos_car_planner.model import TripInput

    manager.book.add(TripInput("Hamburg", datetime(2026, 12, 17, 7), datetime(2026, 12, 17, 19), 85))
    await manager.async_changed()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert ez == [
        (EZ["text"], "2026-12-17T07:00:00+01:00"), (EZ["number"], 85), (EZ["select"], "once"),
    ]
    assert hass.states.get(DELIVERY).state == "ok"
    ez.clear()
    await minute(hass, clock, 3)
    assert ez == []

    # a goal list in Energiezentrale: its single goal is unavailable
    for entity_id in EZ.values():
        hass.states.async_set(entity_id, "unavailable")
    await minute(hass, clock)
    assert hass.states.get(DELIVERY).state == "goal_list"
    assert ir.async_get(hass).async_get_issue(DOMAIN, "energiezentrale_goal_list")
    hass.states.async_set(EZ["select"], "off", {"options": ["off", "once", "weekly"]})
    hass.states.async_set(EZ["text"], "")
    hass.states.async_set(EZ["number"], "80")
    await minute(hass, clock)
    assert hass.states.get(DELIVERY).state == "ok"
    assert hass.states.get(EZ["select"]).state == "once"


async def test_energiezentrale_refused(hass, ez, ez_entry, berlin, clock):
    hass.services.async_remove("number", "set_value")

    async def refuse(call):
        raise ServiceValidationError("no")

    hass.services.async_register("number", "set_value", refuse)
    hass.states.async_set(EZ["number"], "50")
    assert await hass.config_entries.async_setup(ez_entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    manager = ez_entry.runtime_data
    manager.status = STATUS_TRIPS_LOST  # fallback: a departure every morning
    manager.refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    state = hass.states.get(DELIVERY)
    assert (state.state, state.attributes["detail"]) == ("failed", "refused_level")


# ---- settings ----


def quiet_eos(aioclient_mock, car: str) -> None:
    """The entry starts sending after the flow; answer it."""
    aioclient_mock.get(f"{CARS}/{car}", json={})
    for key in KEYS:
        aioclient_mock.put(f"{CARS}/{car}/{key}", json={})


async def test_setup_with_eos(hass, aioclient_mock):
    aioclient_mock.get(CARS, json={"my_car": {}})
    quiet_eos(aioclient_mock, "my_car")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"warn": True, "auto_raise": False, "output": "eos"}
    )
    assert result["step_id"] == "eos"
    settings = {"eos_url": EOS, "min_level": 30, "fallback_time": "07:00:00", "arrival_time": "18:00:00"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], settings)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["eos_car"] == "my_car"  # the only car


async def test_setup_with_eos_errors(hass, aioclient_mock):
    aioclient_mock.get(CARS, json={"my_car": {}, "id4": {}})
    quiet_eos(aioclient_mock, "id4")
    aioclient_mock.get("http://nowhere.test/v1/config/devices/electric_vehicles", exc=aiohttp.ClientConnectionError())
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"warn": True, "auto_raise": False, "output": "eos"}
    )
    base = {"min_level": 30, "fallback_time": "07:00:00", "arrival_time": "18:00:00"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**base, "eos_url": "http://nowhere.test"})
    assert result["errors"] == {"eos_url": "cannot_connect"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**base, "eos_url": EOS})
    assert result["errors"] == {"eos_car": "car_not_found"}  # two cars: which one?
    assert result["description_placeholders"] == {"cars": "id4, my_car"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**base, "eos_url": EOS, "eos_car": "id4"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_setup_with_energiezentrale_suggests_its_entities(hass):
    registry = er.async_get(hass)
    for domain, key in (("select", "schedule"), ("text", "departure"), ("number", "target_soc"),
                        ("number", "pv_target_soc"), ("text", "departure_time")):
        registry.async_get_or_create(domain, "eos_energiezentrale", f"01ENTRYID_{key}", suggested_object_id=f"ez_{key}")
        hass.states.async_set(f"{domain}.ez_{key}", "1")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"warn": True, "auto_raise": False, "output": "energiezentrale"}
    )
    assert result["step_id"] == "energiezentrale"
    suggested = {str(k): k.description["suggested_value"] for k in result["data_schema"].schema if k.description}
    assert suggested["ez_schedule_entity"] == "select.ez_schedule"
    assert suggested["ez_departure_entity"] == "text.ez_departure"
    assert suggested["ez_level_entity"] == "number.ez_target_soc"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"ez_schedule_entity": "select.ez_schedule", "ez_departure_entity": "text.nothing",
                            "ez_level_entity": "number.ez_target_soc", "fallback_time": "07:00:00"},
    )
    assert result["errors"] == {"ez_departure_entity": "entity_missing"}


async def test_back_to_sensors_removes_the_delivery_sensor(hass, fake_eos, ws, entry):
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(DELIVERY).state == "ok"
    hass.config_entries.async_update_entry(entry, options={**entry.data, "output": "sensors"})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(DELIVERY) is None
    assert er.async_get(hass).async_get(DELIVERY) is None
