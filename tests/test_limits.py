"""Raising the charge limits for a trip and setting them back, with a fake car."""

from datetime import datetime, timedelta

import aiohttp
import pytest
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.eos_car_planner.const import DOMAIN, STORAGE_KEY

CAR = "number.test_car_limit"
PLANNER = "input_number.test_planner_maximum"
WARNING = "binary_sensor.eos_car_planner_charge_limit_too_low"
FAR = {"name": "Far", "departure": "2026-12-17T08:00", "return": "2026-12-17T20:00", "level": 95}  # in 20 h


class FakeLimit:
    """A limit entity. mode: ok | refuse (error) | ignore (no change) | revert (shows the new value, then the old)."""

    def __init__(self, hass, entity_id, value, low, step):
        self.hass, self.entity_id = hass, entity_id
        self.attributes = {"min": low, "max": 100, "step": step, "friendly_name": entity_id}
        self.mode = "ok"
        self.writes = []
        self.real = value
        self.show(value)

    def show(self, value, user=None):
        self.hass.states.async_set(self.entity_id, str(value), self.attributes, context=Context(user_id=user))

    def by_hand(self, value, user=None):
        self.real = value
        self.show(value, user)

    async def write(self, value):
        self.writes.append(value)
        if self.mode == "refuse":
            raise HomeAssistantError("The car does not answer")
        if self.mode == "ignore":
            return
        if self.mode == "ok":
            self.real = value
        self.show(value)

    @property
    def shown(self):
        return float(self.hass.states.get(self.entity_id).state)


@pytest.fixture(autouse=True)
def clock(freezer):
    freezer.move_to("2026-12-16T12:00:00+01:00")  # a Wednesday
    return freezer


@pytest.fixture
def settings():
    return {"car_limit_entity": CAR, "max_level_entity": PLANNER, "warn": True, "auto_raise": False}


@pytest.fixture
def entry(hass, settings):
    entry = MockConfigEntry(domain=DOMAIN, title="Car Planner for EOS", data=settings)
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def limits(hass):
    """The car (step 10) and the planner's maximum (step 5), both at 80 %."""
    both = {CAR: FakeLimit(hass, CAR, 80, 50, 10), PLANNER: FakeLimit(hass, PLANNER, 80, 50, 5)}

    async def set_value(call):
        target = call.data["entity_id"]
        await both[target if isinstance(target, str) else target[0]].write(call.data["value"])

    hass.services.async_register("number", "set_value", set_value)
    hass.services.async_register("input_number", "set_value", set_value)
    return both


@pytest.fixture
def car(limits):
    return limits[CAR]


@pytest.fixture
def planner(limits):
    return limits[PLANNER]


@pytest.fixture
def run(hass, clock):
    """Let time pass, minute by minute where it matters."""

    async def run(minutes=1, every=1):
        for _ in range(0, minutes, every):
            clock.tick(timedelta(minutes=every))
            async_fire_time_changed(hass, dt_util.utcnow())
            await hass.async_block_till_done(wait_background_tasks=True)

    return run


async def settle(hass):
    await hass.async_block_till_done(wait_background_tasks=True)


async def listing(ws, start="2026-12-16", end="2027-01-31"):
    return (await ws("list", start=start, end=end))["result"]


async def add(hass, ws, **changes):
    trip = {**FAR, **changes}
    known = {o["uid"] for o in (await listing(ws))["occurrences"]}
    answer = await ws("save", trip=trip)
    assert answer["success"], answer
    await settle(hass)
    return next(o["uid"] for o in (await listing(ws))["occurrences"] if o["uid"] not in known)


async def occurrence(ws, uid, day=None):
    return next(o for o in (await listing(ws))["occurrences"] if o["uid"] == uid and day in (None, o["day"]))


async def tick(ws, uid, day=None, **changes):
    """Save the trip again with the checkbox ticked."""
    data = await listing(ws)
    keys = ("name", "departure", "return", "level")
    if day:
        occ = next(o for o in data["occurrences"] if (o["uid"], o["day"]) == (uid, day))
        trip = {**{k: occ[k] for k in keys}, "raise_limit": True, **changes}
        return await ws("save", uid=uid, day=day, scope="one", trip=trip)
    return await ws("save", uid=uid, trip={**data["trips"][uid], "raise_limit": True, **changes})


# ---- the checkbox ----


async def test_checkbox_raises_both_and_sets_back_at_departure(hass, limits, car, planner, ws, run):
    uid = await add(hass, ws)
    occ = await occurrence(ws, uid)
    assert (occ["limit_state"], occ["raise_limit"]) == ("over", False)
    assert (await listing(ws))["highest_limit"] == 100
    assert hass.states.get(WARNING).state == "on"
    assert car.writes == planner.writes == []  # nothing happens by itself

    assert (await tick(ws, uid))["success"]
    await settle(hass)
    assert (car.shown, planner.shown) == (100, 95)  # each in its own steps, rounded up
    occ = await occurrence(ws, uid)
    assert (occ["limit_state"], occ["raise_limit"]) == ("raised", True)
    raised = (await listing(ws))["raised"]
    assert raised["trips"] == [{"name": "Far", "departure": "2026-12-17T08:00", "source": "chosen"}]
    assert hass.states.get(WARNING).state == "off"

    await run(19 * 60, 30)
    assert (car.shown, planner.shown) == (100, 95)
    await run(61)
    assert (car.shown, planner.shown) == (80, 80)
    await run(20)
    assert (car.writes, planner.writes) == ([100, 80], [95, 80])
    assert (await listing(ws))["raised"] is None


async def test_only_the_limit_that_is_too_low_is_raised(hass, limits, car, planner, ws):
    planner.by_hand(100)
    uid = await add(hass, ws)
    await tick(ws, uid)
    await settle(hass)
    assert (car.writes, planner.writes) == ([100], [])


async def test_unreachable_level_is_raised_as_far_as_possible(hass, limits, car, planner, ws):
    car.attributes["max"] = 90
    car.show(80)
    uid = await add(hass, ws)
    assert (await listing(ws))["highest_limit"] == 90
    await tick(ws, uid)
    await settle(hass)
    assert car.shown == 90
    occ = await occurrence(ws, uid)
    assert (occ["limit_state"], occ["limit"]["level"]) == ("over", 90)
    assert hass.states.get(WARNING).state == "on"


async def test_set_back_now(hass, limits, car, planner, ws, run):
    uid = await add(hass, ws)
    await tick(ws, uid)
    await settle(hass)
    await ws("set_back")
    await settle(hass)
    assert (car.shown, planner.shown) == (80, 80)
    await run(30)
    occ = await occurrence(ws, uid)
    assert (occ["limit_state"], occ["raise_limit"], car.writes) == ("over", False, [100, 80])
    await tick(ws, uid)
    await settle(hass)
    assert car.shown == 100


@pytest.mark.parametrize(
    "change",
    [
        {"cancel": True},
        {"level": 70},
        {"raise_limit": False},
        {"departure": "2026-12-25T08:00", "return": None},  # moved out of the 36 hours
    ],
)
async def test_set_back_when_the_trip_no_longer_needs_it(hass, limits, car, planner, ws, change):
    uid = await add(hass, ws)
    await tick(ws, uid)
    await settle(hass)
    if change.pop("cancel", False):
        await ws("cancel", uid=uid)
    else:
        assert (await ws("save", uid=uid, trip={**FAR, "raise_limit": True, **change}))["success"]
    await settle(hass)
    assert (car.shown, planner.shown) == (80, 80)


async def test_a_small_change_keeps_the_raise(hass, limits, car, ws):
    uid = await add(hass, ws)
    await tick(ws, uid)
    await ws("save", uid=uid, trip={**FAR, "departure": "2026-12-17T10:00", "level": 85, "raise_limit": True})
    await settle(hass)
    assert car.shown == 90  # follows the level
    assert (await occurrence(ws, uid))["limit_state"] == "raised"


async def test_series_split_keeps_the_raise(hass, limits, car, ws):
    thursday = {"days": [3, 4], "return": None}
    uid = await add(hass, ws, **thursday, raise_limit=True)
    assert car.shown == 100
    new = {**FAR, **thursday, "raise_limit": True, "level": 92}
    await ws("save", uid=uid, scope="following", day="2026-12-17", trip=new)
    await settle(hass)
    assert (car.shown, car.writes) == (100, [100])
    assert (await listing(ws))["raised"]["trips"][0]["departure"] == "2026-12-17T08:00"


async def test_one_trip_of_a_series(hass, limits, car, ws, run):
    uid = await add(hass, ws, days=[3, 4], **{"return": None})
    await tick(ws, uid, "2026-12-18")
    await settle(hass)
    assert (await occurrence(ws, uid, "2026-12-17"))["limit_state"] == "over"
    friday = await occurrence(ws, uid, "2026-12-18")
    assert (friday["limit_state"], friday["raise_at"], friday["changed"]) == ("planned", "2026-12-17T08:00", True)
    assert car.writes == []
    await run(20 * 60, 10)
    assert car.shown == 100
    await run(24 * 60, 10)
    assert car.shown == 80


async def test_the_trip_before_is_not_influenced(hass, limits, car, planner, ws, run):
    """Every Monday 80 %, this Tuesday 90 %, planned at the weekend."""
    await add(hass, ws, name="Monday", level=80, departure="2026-12-21T07:00", days=[0], **{"return": "2026-12-21T17:00"})
    uid = await add(hass, ws, name="Tuesday", level=90, departure="2026-12-22T07:00", raise_limit=True, **{"return": None})
    occ = await occurrence(ws, uid)
    assert (occ["limit_state"], occ["raise_at"]) == ("planned", "2026-12-21T07:00")
    assert hass.states.get(WARNING).state == "off"
    await run(114 * 60 + 50, 10)  # Monday 06:50, 24 h before Tuesday's trip
    assert (car.writes, planner.writes) == ([], [])
    needed = hass.states.get("sensor.eos_car_planner_needed_charge_level")
    assert (float(needed.state), needed.attributes["decisive_trip"]["name"]) == (80, "Monday")
    await run(10)
    assert (car.shown, planner.shown) == (90, 90)
    assert float(hass.states.get("sensor.eos_car_planner_needed_charge_level").state) == 90
    await run(23 * 60, 10)
    assert (car.shown, planner.shown) == (90, 90)
    await run(60, 10)
    assert (car.shown, planner.shown) == (80, 80)


async def test_no_time_to_charge_between_two_trips(hass, limits, car, ws):
    """Home for 5 h only: the charge for the second trip must be there before the first."""
    await add(hass, ws, name="First", level=70, departure="2026-12-16T20:00", **{"return": "2026-12-17T03:00"})
    await add(hass, ws, raise_limit=True)
    assert car.shown == 100
    needed = hass.states.get("sensor.eos_car_planner_needed_charge_level")
    assert (float(needed.state), needed.attributes["decisive_trip"]["name"]) == (95, "Far")


async def test_a_new_trip_before_a_raised_one(hass, limits, car, ws):
    await add(hass, ws, raise_limit=True, **{"return": None})
    assert car.shown == 100
    await add(hass, ws, name="Errand", level=50, departure="2026-12-16T16:00", **{"return": "2026-12-16T18:00"})
    assert car.shown == 80


async def test_two_trips_with_different_needs(hass, limits, car, planner, ws, run):
    near = await add(hass, ws, name="Near", level=85, departure="2026-12-17T04:00", raise_limit=True, **{"return": None})
    assert (car.shown, planner.shown) == (90, 85)
    far = await add(hass, ws, level=100, **{"return": None})
    assert (await occurrence(ws, far))["limit_state"] == "over"  # its own decision
    await tick(ws, far)  # 4 h later: too close to charge in between
    await settle(hass)
    assert (car.shown, planner.shown) == (100, 100)
    await ws("cancel", uid=near)
    await settle(hass)
    assert (car.shown, planner.shown) == (100, 100)
    await ws("cancel", uid=far)
    await settle(hass)
    assert (car.shown, planner.shown) == (80, 80)  # the very first value, not the one in between


async def test_the_demanding_trip_leaves_first(hass, limits, car, planner, ws, run):
    for name, level, departure in (("Far", 100, "2026-12-16T14:00"), ("Less", 85, "2026-12-17T08:00")):
        uid = await add(hass, ws, name=name, level=level, departure=departure, **{"return": None})
        await tick(ws, uid)
    await run(130, 10)
    assert (car.shown, planner.shown) == (90, 85)


# ---- changed by hand ----


@pytest.mark.parametrize("user", ["someone", None])
async def test_changed_by_hand_is_kept(hass, limits, car, planner, ws, run, user):
    uid = await add(hass, ws)
    await tick(ws, uid)
    await run(20)
    car.by_hand(90, user)
    await run(5)
    assert (await listing(ws))["raised"]["by_hand"] == [CAR]
    await run(21 * 60, 20)
    assert (car.shown, car.writes) == (90, [100])
    assert planner.shown == 80  # this one was still ours


async def test_set_back_to_the_old_value_by_hand_soon_after(hass, limits, car, ws, run):
    """Looks like "the car did not take it", but a user did it: no fight."""
    uid = await add(hass, ws)
    await tick(ws, uid)
    await run(3)
    car.by_hand(80, "someone")
    await run(30)
    assert car.writes == [100]
    assert (await occurrence(ws, uid))["raise_limit"] is False
    await tick(ws, uid)  # ticking again is a new decision
    await settle(hass)
    assert car.shown == 100


async def test_changed_by_hand_just_before_departure(hass, limits, car, ws, run):
    uid = await add(hass, ws, departure="2026-12-16T13:00", **{"return": None})
    await tick(ws, uid)
    await run(59)
    car.by_hand(70)
    await run(10)
    assert (car.shown, car.writes) == (70, [100])


# ---- failures ----


@pytest.mark.parametrize("mode", ["refuse", "ignore", "revert"])
async def test_the_car_does_not_take_the_raise(hass, limits, car, planner, ws, run, mode):
    uid = await add(hass, ws)
    car.mode = mode
    await tick(ws, uid)
    for _ in range(30):
        if mode == "revert":
            car.show(car.real)  # the next poll
        await run(1)
    assert car.writes == [100, 100, 100]
    problem = (await listing(ws))["raised"]["problems"][0]
    assert (problem["restoring"], problem["given_up"]) == (False, True)
    if mode == "refuse":
        assert problem["detail"] == "The car does not answer"
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"raise_failed_{CAR}")
    occ = await occurrence(ws, uid)
    assert occ["limit_state"] == "over"
    car.mode = "ok"
    await ws("retry")
    await run(16)
    assert (await listing(ws))["raised"]["problems"] == []
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"raise_failed_{CAR}") is None
    await ws("set_back")
    await settle(hass)
    assert (car.shown, planner.shown) == (80, 80)


@pytest.mark.parametrize("mode", ["refuse", "ignore", "revert"])
async def test_a_failed_restore_is_retried_and_reported(hass, limits, car, ws, run, mode):
    uid = await add(hass, ws)
    await tick(ws, uid)
    await run(20)
    car.mode = mode
    await ws("cancel", uid=uid)
    for _ in range(40):
        if mode == "revert":
            car.show(car.real)
        await run(1)
    assert len(car.writes) >= 7
    assert (await listing(ws))["raised"]["problems"][0]["restoring"] is True
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"restore_failed_{CAR}")
    car.mode = "ok"
    await run(30)
    assert car.shown == 80
    assert (await listing(ws))["raised"] is None
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"restore_failed_{CAR}") is None


async def test_car_unavailable_when_raising_and_when_restoring(hass, limits, car, planner, ws, run):
    car.show("unavailable")
    uid = await add(hass, ws)
    await tick(ws, uid)
    await settle(hass)
    assert (car.writes, planner.shown) == ([], 95)
    assert (await listing(ws))["raised"]["problems"][0]["kind"] == "unavailable"
    car.show(80)
    await settle(hass)
    assert car.shown == 100
    car.show("unknown")
    await ws("cancel", uid=uid)
    await settle(hass)
    assert car.writes == [100]
    car.show(100)
    await settle(hass)
    assert car.shown == 80


# ---- restart ----


async def test_restart_while_raised(hass, limits, car, planner, ws, run, entry, hass_storage):
    uid = await add(hass, ws)
    await tick(ws, uid)
    await settle(hass)
    assert hass_storage[STORAGE_KEY]["data"]["limits"]["records"][CAR]["previous"] == 80
    assert await hass.config_entries.async_unload(entry.entry_id)
    car.show("unavailable")  # the car integration starts later
    await run(22 * 60, 60)  # the departure passes while Home Assistant is down
    assert await hass.config_entries.async_setup(entry.entry_id)
    await settle(hass)
    assert (car.writes, planner.shown) == ([100], 80)
    car.show(100)
    await settle(hass)
    assert car.shown == 80


async def test_restart_between_saving_and_writing(hass, limits, car, ws, run, entry, hass_storage):
    uid = await add(hass, ws)
    await tick(ws, uid)
    await settle(hass)
    await hass.config_entries.async_unload(entry.entry_id)
    car.by_hand(80)  # as if the write never reached the car
    await hass.config_entries.async_setup(entry.entry_id)
    await run(8)
    assert car.shown == 100


async def test_removing_the_integration_sets_back(hass, limits, car, planner, ws, entry):
    uid = await add(hass, ws)
    await tick(ws, uid)
    await settle(hass)
    await hass.config_entries.async_remove(entry.entry_id)
    await settle(hass)
    assert (car.shown, planner.shown) == (80, 80)
    assert not removal_notices(hass)


def removal_notices(hass):
    from homeassistant.components import persistent_notification

    return persistent_notification._async_get_or_create_notifications(hass)


async def test_removing_the_integration_when_the_car_refuses(hass, limits, car, planner, ws, entry):
    uid = await add(hass, ws)
    await tick(ws, uid)
    await settle(hass)
    car.mode = "refuse"
    await hass.config_entries.async_remove(entry.entry_id)
    await settle(hass)
    assert (car.shown, planner.shown) == (100, 80)
    (notice,) = removal_notices(hass).values()  # nobody tries again, so the user must know
    assert CAR in notice["message"] and "80" in notice["message"] and PLANNER not in notice["message"]


# ---- a car that rounds, and errors from its integration ----


async def test_a_car_that_rounds_is_set_back(hass, limits, car, planner, ws, run):
    """Its entity says steps of 1, but the car only knows steps of 10."""
    car.attributes["step"] = 1
    car.show(80)
    write = car.write

    async def rounding(value):
        await write(value)
        car.by_hand(-(-value // 10) * 10)

    car.write = rounding
    await add(hass, ws, level=85, raise_limit=True)
    assert car.shown == 90
    await run(20)
    assert (car.shown, car.writes) == (90, [85])  # not written again and again
    raised = (await listing(ws))["raised"]
    assert (raised["by_hand"], raised["problems"]) == ([], [])
    await run(20 * 60, 5)
    assert (car.shown, planner.shown, car.writes) == (80, 80, [85, 80])
    assert (await listing(ws))["raised"] is None


async def test_a_car_that_rounds_the_old_value_too(hass, limits, car, ws, run):
    car.attributes["step"] = 1
    car.by_hand(73)
    write = car.write

    async def rounding(value):
        await write(value)
        car.by_hand(-(-value // 10) * 10)

    car.write = rounding
    await add(hass, ws, level=95, raise_limit=True)
    assert car.shown == 100
    await run(21 * 60, 5)
    assert (car.shown, car.writes) == (80, [95, 73])  # as near as the car can
    assert (await listing(ws))["raised"] is None


async def test_an_unexpected_error_does_not_stop_the_other_limit(hass, limits, car, planner, ws, run):
    async def broken(value):
        car.writes.append(value)
        raise aiohttp.ClientConnectionError("cloud gone")

    write, car.write = car.write, broken
    await add(hass, ws, raise_limit=True)
    assert planner.shown == 95
    (problem,) = (await listing(ws))["raised"]["problems"]
    assert (problem["name"], problem["kind"], problem["detail"]) == (CAR, "failed", "cloud gone")
    car.write = write
    await run(6)
    assert car.shown == 100


# ---- settings ----


@pytest.mark.parametrize("warn", [True, False])
@pytest.mark.parametrize("auto_raise", [True, False])
async def test_warning_and_automatic(hass, limits, car, planner, ws, run, entry, warn, auto_raise):
    hass.config_entries.async_update_entry(entry, options={**entry.data, "warn": warn, "auto_raise": auto_raise})
    await hass.config_entries.async_reload(entry.entry_id)
    uid = await add(hass, ws, departure="2026-12-18T08:00", **{"return": None})  # in 44 h
    occ = await occurrence(ws, uid)
    assert car.writes == []  # too early in any case
    assert occ["limit_state"] == ("planned" if auto_raise else "over")
    assert (occ["effective_level"], occ["limit"]["level"]) == (95, 80)  # shown with every setting
    assert hass.states.get(WARNING).state == ("on" if warn and not auto_raise else "off")
    assert (await listing(ws))["warn"] is warn
    await run(9 * 60, 10)  # 35 h before
    assert (car.shown, planner.shown) == ((100, 95) if auto_raise else (80, 80))
    if auto_raise:
        assert (await listing(ws))["raised"]["trips"][0]["source"] == "automatic"
    await run(36 * 60, 30)
    assert (car.shown, planner.shown) == (80, 80)


async def test_failures_are_shown_with_the_warning_off(hass, limits, car, ws, run, entry):
    hass.config_entries.async_update_entry(entry, options={**entry.data, "warn": False, "auto_raise": True})
    await hass.config_entries.async_reload(entry.entry_id)
    car.mode = "refuse"
    await add(hass, ws)
    await run(12)
    assert (await listing(ws))["raised"]["problems"]
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"raise_failed_{CAR}")


@pytest.fixture
async def automatic(hass, ws, entry):
    hass.config_entries.async_update_entry(entry, options={**entry.data, "auto_raise": True})
    await hass.config_entries.async_reload(entry.entry_id)


async def test_automatic_not_again_after_set_back(hass, limits, car, ws, run, automatic):
    uid = await add(hass, ws)
    assert car.shown == 100
    await ws("set_back")
    await run(60, 5)
    assert (car.shown, car.writes) == (80, [100, 80])
    occ = await occurrence(ws, uid)
    assert (occ["limit_state"], occ["raise_limit"]) == ("over", False)
    await add(hass, ws, name="Other", departure="2026-12-17T10:00")
    assert car.shown == 100  # another trip is another decision


async def test_automatic_does_not_fight_the_user(hass, limits, car, ws, run, automatic):
    await add(hass, ws)
    await run(20)
    car.by_hand(80)
    await run(120, 5)
    assert (car.shown, car.writes) == (80, [100])


async def test_automatic_switched_off_sets_back(hass, limits, car, ws, entry, automatic):
    await add(hass, ws)
    assert car.shown == 100
    hass.config_entries.async_update_entry(entry, options={**entry.data, "auto_raise": False})
    await hass.config_entries.async_reload(entry.entry_id)
    await settle(hass)
    assert car.shown == 80


async def test_automatic_restart_while_raised(hass, limits, car, ws, run, entry, automatic):
    await add(hass, ws)
    await hass.config_entries.async_reload(entry.entry_id)
    await run(20)
    assert (car.shown, car.writes) == (100, [100])
    await run(20 * 60, 30)
    assert car.shown == 80


async def test_without_a_car_limit_nothing_is_raised(hass, limits, car, planner, ws, entry):
    hass.config_entries.async_update_entry(entry, options={"car_limit_entity": None, "max_level_entity": PLANNER, "warn": True, "auto_raise": True})
    await hass.config_entries.async_reload(entry.entry_id)
    uid = await add(hass, ws)
    occ = await occurrence(ws, uid)
    assert occ["limit_state"] == "over"
    assert (await listing(ws))["highest_limit"] is None
    await tick(ws, uid)
    await settle(hass)
    assert (await occurrence(ws, uid))["limit_state"] == "over"
    assert planner.writes == []


async def test_limit_changes_while_a_trip_is_planned(hass, limits, car, planner, ws):
    uid = await add(hass, ws, level=75)
    assert (await occurrence(ws, uid))["limit_state"] is None
    car.by_hand(70)
    await settle(hass)
    assert (await occurrence(ws, uid))["limit_state"] == "over"
    car.by_hand(80)
    await settle(hass)
    assert (await occurrence(ws, uid))["limit_state"] is None


async def test_limit_set_in_the_cars_app(hass, limits, car, planner, ws, entry):
    """It is only passed on to the card; the planner's own limits work as before."""
    assert (await listing(ws))["hand_limit"] is None
    form = await hass.config_entries.options.async_init(entry.entry_id)
    base = {"car_limit_entity": CAR, "max_level_entity": PLANNER, "warn": True, "auto_raise": False}
    await hass.config_entries.options.async_configure(form["flow_id"], {**base, "hand_limit": 80})
    await hass.async_block_till_done()
    assert (await listing(ws))["hand_limit"] == 80
    uid = await add(hass, ws)
    await tick(ws, uid)
    await settle(hass)
    assert (await occurrence(ws, uid))["limit_state"] == "raised"
    assert (await listing(ws))["hand_limit"] == 80  # the card still marks the trip: only the user can change this one
    form = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(form["flow_id"], base)  # field emptied
    await hass.async_block_till_done()
    assert (await listing(ws))["hand_limit"] is None


def test_departure_is_in_twenty_hours():
    assert datetime.fromisoformat(FAR["departure"]) - datetime(2026, 12, 16, 12) == timedelta(hours=20)
