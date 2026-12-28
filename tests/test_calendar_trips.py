"""Trips from calendar events: the marker line and the mapping to trips."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.eos_car_planner.calendar_trips import (
    NOTE_LEVEL,
    Marker,
    calendar_trips,
    clean_marker,
    event_trip,
    find_marker,
)

TZ = ZoneInfo("Europe/Berlin")
SEVEN = time(7, 0)
SIX_PM = time(18, 0)


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("Car:", Marker(None, False)),
        ("car: 80", Marker(80, False)),
        ("CAR: 80 %", Marker(80, False)),
        ("  Car:80%", Marker(80, False)),
        ("Car: 90 % +", Marker(90, True)),
        ("car:90+", Marker(90, True)),
        ("Car: +", Marker(None, True)),
        ("Car: 72,5 %", Marker(72.5, False)),
        ("Meeting in Munich\nCar: 70\nBring the papers", Marker(70, False)),
        ("Car: 60\nCar: 90", Marker(60, False)),  # the first one counts
        ("Car: lots", Marker(None, False, unreadable=True)),
        ("Car: 150 %", Marker(None, False, unreadable=True)),
        ("Car: 0", Marker(None, False, unreadable=True)),
        ("<p>Agenda</p><p>Car: 85 %</p>", Marker(85, False)),
        ("Line one<br>car: 65", Marker(65, False)),
        ("Car:&nbsp;80 %", Marker(80, False)),  # HTML signs without any tag
        ("Car:\u00a075&nbsp;+", Marker(75, True)),
    ],
)
def test_marker(description, expected):
    assert find_marker(description, "Car") == expected


@pytest.mark.parametrize(
    "description",
    [None, "", "The car keys are in the drawer", "Take the car: it is charged", "Carpool: 3 people", "Car 80"],
)
def test_no_marker(description):
    assert find_marker(description, "Car") is None


def test_marker_word_from_the_settings():
    assert find_marker("Auto: 70 %", "Auto") == Marker(70, False)
    assert find_marker("auto:70", "Auto:") == Marker(70, False)  # typed with the colon
    assert find_marker("Car: 70", "Auto") is None
    assert find_marker("E.V.: 70", "E.V.") == Marker(70, False)  # no regex surprises
    assert find_marker("Car: 70", "") is None
    assert clean_marker(" Auto: ") == "Auto"


def event(start, end, description="Car: 80", summary="Munich"):
    return {"start": start, "end": end, "summary": summary, "description": description}


def trip(e, source="calendar.family"):
    return event_trip(source, e, "Car", TZ, SEVEN, SIX_PM)


def test_timed_event():
    t = trip(event("2026-12-21T07:00:00+01:00", "2026-12-21T15:00:00+01:00", "Car: 90 % +"))
    assert (t.name, t.departure, t.duration, t.level, t.raise_limit) == (
        "Munich", datetime(2026, 12, 21, 7), timedelta(hours=8), 90, True,
    )
    assert (t.source, t.note, t.recurring) == ("calendar.family", None, False)
    assert t.uid.startswith("cal") and "/" not in t.uid


def test_times_become_local_wall_clock():
    t = trip(event("2026-12-21T06:00:00+00:00", "2026-12-21T14:00:30+00:00"))
    assert t.departure == datetime(2026, 12, 21, 7)
    assert t.duration == timedelta(hours=8)  # seconds dropped


def test_all_day_events():
    one = trip(event("2026-12-21", "2026-12-22"))
    assert (one.departure, one.duration) == (datetime(2026, 12, 21, 7), timedelta(hours=11))
    three = trip(event("2026-12-21", "2026-12-24"))
    assert three.departure + three.duration == datetime(2026, 12, 23, 18)


def test_unknown_return():
    assert trip(event("2026-12-21T07:00:00+01:00", "2026-12-21T07:00:00+01:00")).duration is None
    assert trip(event("2026-12-21T07:00:00+01:00", "2027-04-01T07:00:00+02:00")).duration is None  # > 60 days


def test_not_a_trip():
    assert trip(event("2026-12-21T07:00:00+01:00", "2026-12-21T08:00:00+01:00", "Dentist")) is None
    assert trip(event("not a time", "2026-12-21T08:00:00+01:00")) is None


def test_unreadable_level_still_a_trip():
    t = trip(event("2026-12-21T07:00:00+01:00", "2026-12-21T08:00:00+01:00", "Car: a lot"))
    assert (t.level, t.note) == (None, NOTE_LEVEL)


def test_no_title():
    assert trip(event("2026-12-21T07:00:00+01:00", "2026-12-21T08:00:00+01:00", summary="")).name == "Calendar"


def test_ids_stable_and_distinct():
    a = event("2026-12-21T07:00:00+01:00", "2026-12-21T08:00:00+01:00")
    assert trip(a).uid == trip(dict(a, summary="Other title", description="Car: 60")).uid  # same start
    assert trip(a).uid != trip(a, "calendar.other").uid
    trips = calendar_trips("calendar.family", [a, dict(a), event("2026-12-22", "2026-12-23")], "Car", TZ, SEVEN, SIX_PM)
    assert len({t.uid for t in trips}) == 3


def test_stored_and_loaded():
    from custom_components.eos_car_planner.model import Trip

    t = trip(event("2026-12-21T07:00:00+01:00", "2026-12-21T08:00:00+01:00", "Car: x"))
    again = Trip.from_dict(t.as_dict())
    assert (again.source, again.note, again.departure) == (t.source, t.note, t.departure)
    assert date(2026, 12, 21) == again.first_day
