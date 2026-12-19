"""Skipping public holidays. 2026-12-16 is a Wednesday, and so is 2027-01-06 (Epiphany, only in some regions)."""

from datetime import date, datetime

import pytest
import voluptuous as vol
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType

from custom_components.eos_car_planner.const import DOMAIN
from custom_components.eos_car_planner.model import Trip, TripBook
from custom_components.eos_car_planner.public_holidays import PublicHolidays, countries, regions

OFFICE = {"name": "Office", "departure": "2026-12-16T07:00", "days": [2], "skip_holidays": True}  # Wednesdays
FRIDAYS = {**OFFICE, "name": "Friday", "days": [4]}
NEXT = "sensor.eos_car_planner_next_departure"
LEVEL = "sensor.eos_car_planner_needed_charge_level"


@pytest.fixture(autouse=True)
def clock(freezer):
    freezer.move_to("2026-12-16T12:00:00+01:00")
    return freezer


@pytest.fixture(autouse=True)
def place(hass, entry):
    """Bavaria."""
    hass.config.country = "DE"
    hass.config_entries.async_update_entry(entry, data={**entry.data, "country": "DE", "region": "BY"})


async def listed(ws, start="2026-12-17", end="2027-01-08"):
    answer = (await ws("list", start=start, end=end))["result"]
    return answer, {o["day"]: ("skipped" if o["skipped"] else "cancelled" if o["cancelled"] else "trip", o["holiday"]) for o in answer["occurrences"]}


async def use(hass, entry, **options):
    hass.config_entries.async_update_entry(entry, options={**entry.options, **options})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()


async def test_region_and_weekday(hass, ws, entry):
    await ws("save", trip=OFFICE)
    answer, days = await listed(ws)
    # 25 and 26 December and 1 January are no Wednesdays: nothing happens
    assert days == {"2026-12-23": ("trip", None), "2026-12-30": ("trip", None), "2027-01-06": ("skipped", "Epiphany")}
    assert answer["holidays"] == {"country": "DE", "region": "BY"}
    for region in ("BE", "nationwide", None):  # no holiday there
        await use(hass, entry, region=region)
        assert (await listed(ws))[1]["2027-01-06"] == ("trip", None)
    await use(hass, entry, region="BW")
    assert (await listed(ws))[1]["2027-01-06"][0] == "skipped"


async def test_year_change(hass, ws):
    await ws("save", trip=FRIDAYS)
    _, days = await listed(ws)
    assert days == {
        "2026-12-18": ("trip", None),
        "2026-12-25": ("skipped", "Christmas Day"),
        "2027-01-01": ("skipped", "New Year's Day"),
        "2027-01-08": ("trip", None),
    }
    _, days = await listed(ws, "2027-12-20", "2028-01-10")
    assert [d for d, (state, _) in days.items() if state == "skipped"] == []  # both on a Saturday
    _, days = await listed(ws, "2027-03-20", "2027-04-01")
    assert days["2027-03-26"] == ("skipped", "Good Friday")


async def test_skipped_days_do_not_count(hass, ws, clock):
    clock.move_to("2026-12-24T12:00:00+01:00")
    await ws("save", trip={**FRIDAYS, "level": 95})
    await ws("save", trip={"name": "Later", "departure": "2026-12-26T09:00", "level": 60})
    assert hass.states.get(NEXT).state == "2026-12-26T08:00:00+00:00"
    assert float(hass.states.get(LEVEL).state) == 60
    events = await hass.services.async_call(
        "calendar", "get_events",
        {"entity_id": "calendar.eos_car_planner_trips", "start_date_time": "2026-12-24 00:00:00", "end_date_time": "2027-01-09 00:00:00"},
        blocking=True, return_response=True,
    )
    assert [e["start"][:10] for e in events["calendar.eos_car_planner_trips"]["events"]] == ["2026-12-26", "2027-01-08"]


async def test_a_skipped_day_does_not_raise_the_limit(hass, ws, entry, clock):
    clock.move_to("2026-12-24T12:00:00+01:00")
    writes = []

    async def set_value(call):
        writes.append(call.data["value"])

    hass.services.async_register("number", "set_value", set_value)
    hass.services.async_register("input_number", "set_value", set_value)
    for entity_id in ("number.my_car_charge_limit", "input_number.car_for_eos_max_soc"):
        hass.states.async_set(entity_id, "80", {"min": 50, "max": 100, "step": 10})
    await ws("save", trip={**FRIDAYS, "level": 90, "raise_limit": True})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert writes == []
    uid = (await listed(ws))[0]["occurrences"][0]["uid"]
    await ws("drive", uid=uid, day="2026-12-25", drive=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert writes == [90, 90]


async def test_drive_anyway_and_undo(hass, ws, entry):
    await ws("save", trip=FRIDAYS)
    uid = (await listed(ws))[0]["occurrences"][0]["uid"]
    assert (await ws("drive", uid=uid, day="2026-12-25", drive=True))["success"]
    answer, days = await listed(ws)
    assert days["2026-12-25"] == ("trip", "Christmas Day")
    assert days["2027-01-01"][0] == "skipped"  # only that one day
    assert not any(o["changed"] for o in answer["occurrences"])
    await use(hass, entry)  # stored
    assert (await listed(ws))[1]["2026-12-25"][0] == "trip"
    # cancelling and restoring keeps "drive anyway"
    await ws("cancel", uid=uid, scope="one", day="2026-12-25")
    assert (await listed(ws))[1]["2026-12-25"][0] == "cancelled"
    await ws("restore", uid=uid, day="2026-12-25")
    assert (await listed(ws))[1]["2026-12-25"][0] == "trip"
    await ws("drive", uid=uid, day="2026-12-25", drive=False)
    assert (await listed(ws))[1]["2026-12-25"][0] == "skipped"
    assert (await ws("drive", uid=uid, day="2026-12-24", drive=True))["error"]["code"] == "not_found"


async def test_a_day_changed_by_hand_is_not_skipped(hass, ws):
    await ws("save", trip={**FRIDAYS, "skip_holidays": False})
    uid = (await listed(ws))[0]["occurrences"][0]["uid"]
    changed = {"name": "Friday", "departure": "2026-12-25T10:00"}
    await ws("save", uid=uid, scope="one", day="2026-12-25", trip=changed)
    await ws("save", uid=uid, trip=FRIDAYS)  # skipping is turned on later
    _, days = await listed(ws)
    assert (days["2026-12-25"][0], days["2027-01-01"][0]) == ("trip", "skipped")
    # saved without a difference: still a decision for that day
    await ws("save", uid=uid, scope="one", day="2027-01-01", trip={"name": "Friday", "departure": "2027-01-01T07:00"})
    assert (await listed(ws))[1]["2027-01-01"][0] == "trip"


async def test_this_and_following_keeps_the_choices(hass, ws):
    await ws("save", trip=FRIDAYS)
    uid = (await listed(ws))[0]["occurrences"][0]["uid"]
    await ws("drive", uid=uid, day="2027-01-01", drive=True)
    await ws("save", uid=uid, scope="following", day="2026-12-25", trip={**FRIDAYS, "departure": "2026-12-25T08:00"})
    _, days = await listed(ws)
    assert (days["2026-12-25"][0], days["2027-01-01"][0]) == ("skipped", "trip")


async def test_single_trips_are_never_skipped(hass, ws):
    await ws("save", trip={"name": "Family", "departure": "2026-12-25T10:00", "skip_holidays": True})
    assert (await listed(ws))[1] == {"2026-12-25": ("trip", None)}


async def test_off_by_default_and_without_country(hass, ws, entry):
    plain = {k: v for k, v in FRIDAYS.items() if k != "skip_holidays"}
    await ws("save", trip=plain)
    assert all(state == "trip" for state, _ in (await listed(ws))[1].values())
    await ws("save", trip=FRIDAYS)
    for place in ({"country": None}, {"country": "DE", "region": "XX"}):  # an unknown region: better charge than skip
        await use(hass, entry, **place)
        answer, days = await listed(ws)
        assert answer["holidays"] is None
        assert all(state == "trip" for state, _ in days.values())


def test_trips_stored_by_an_older_version():
    old = {
        "uid": "a", "name": "Old", "departure": "2026-12-18T07:00", "duration_min": None, "level": None,
        "days": [4], "until": None, "exceptions": {"2027-01-01": {"level": 90}},
    }
    book = TripBook([Trip.from_dict(old)], holiday=lambda day: "Holiday")
    found = book.occurrences(datetime(2026, 12, 17), datetime(2027, 1, 9))
    assert [(o.day.isoformat(), o.level, o.off) for o in found] == [
        ("2026-12-18", None, False), ("2026-12-25", None, False), ("2027-01-01", 90, False), ("2027-01-08", None, False),
    ]


def test_library():
    assert "DE" in countries()
    assert any(option["value"] == "BY" for option in regions("DE"))
    assert PublicHolidays("DE", "BY", "de").name(date(2027, 1, 6)) == "Heilige Drei Könige"
    assert PublicHolidays("DE", "BY", "fr").name(date(2027, 1, 6))  # a language the library does not have
    assert PublicHolidays("DE", None, "en-GB").name(date(2026, 12, 24)) is None


async def test_settings(hass, entry, berlin):
    """Existing installation: Home Assistant's country is suggested, the region is asked and never guessed."""
    hass.config_entries.async_update_entry(entry, data={"car_limit_entity": "number.my_car_charge_limit"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert (entry.runtime_data.country, entry.runtime_data.region) == ("DE", None)
    form = await hass.config_entries.options.async_init(entry.entry_id)
    key = next(k for k in form["data_schema"].schema if k == "country")
    assert key.description["suggested_value"] == "DE"
    values = {"warn": True, "auto_raise": False, "country": "DE"}
    form = await hass.config_entries.options.async_configure(form["flow_id"], values)
    assert (form["type"], form["step_id"]) == (FlowResultType.FORM, "region")
    assert all(not k.description for k in form["data_schema"].schema)
    assert all(isinstance(k, vol.Optional) for k in form["data_schema"].schema)  # "Required" would be preselected
    form = await hass.config_entries.options.async_configure(form["flow_id"], {})
    assert form["errors"] == {"region": "region_needed"}
    await hass.config_entries.options.async_configure(form["flow_id"], {"region": "BY"})
    await hass.async_block_till_done()
    assert entry.runtime_data.region == "BY"
    # another country: the old region is not suggested and not kept
    form = await hass.config_entries.options.async_init(entry.entry_id)
    form = await hass.config_entries.options.async_configure(form["flow_id"], {**values, "country": "AT"})
    assert all(not k.description for k in form["data_schema"].schema)
    await hass.config_entries.options.async_configure(form["flow_id"], {"region": "nationwide"})
    await hass.async_block_till_done()
    assert (entry.runtime_data.country, entry.runtime_data.region) == ("AT", "nationwide")
    # no country: no question
    form = await hass.config_entries.options.async_init(entry.entry_id)
    done = await hass.config_entries.options.async_configure(form["flow_id"], {"warn": True, "auto_raise": False})
    assert done["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.holidays is None


async def test_first_setup(hass, entry):
    await hass.config_entries.async_remove(entry.entry_id)
    form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    form = await hass.config_entries.flow.async_configure(form["flow_id"], {"warn": True, "auto_raise": False, "country": "DE"})
    form = await hass.config_entries.flow.async_configure(form["flow_id"], {})
    assert (form["step_id"], form["errors"]) == ("region", {"region": "region_needed"})
    done = await hass.config_entries.flow.async_configure(form["flow_id"], {"region": "BY"})
    assert (done["type"], done["data"]["region"]) == (FlowResultType.CREATE_ENTRY, "BY")
