"""Repeats, changes of single occurrences, clock changes, and the choice of the next departure."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.eos_car_planner.const import LOOKAHEAD, MIN_HOME_TIME, WINDOW
from custom_components.eos_car_planner.model import (
    ALL_DAYS,
    SCOPE_ALL,
    SCOPE_FOLLOWING,
    SCOPE_ONE,
    Trip,
    TripBook,
    TripError,
    TripInput,
    make_plan,
    to_instant,
)

TZ = ZoneInfo("Europe/Berlin")
WEEKDAYS = (0, 1, 2, 3, 4)
# 2026-12-16 is a Wednesday
WED = date(2026, 12, 16)


def at(text: str) -> datetime:
    return datetime.fromisoformat(text)


def trip(departure="2026-12-16T07:00", return_=None, level=None, days=(), until=None, name="Office") -> TripInput:
    return TripInput(
        name=name,
        departure=at(departure),
        return_=at(return_) if return_ else None,
        level=level,
        days=days,
        until=date.fromisoformat(until) if until else None,
    )


def listed(book: TripBook, start="2026-12-14T00:00", end="2027-01-11T00:00", cancelled=False) -> list[str]:
    return [f"{o.departure:%m-%d %H:%M}" for o in book.occurrences(at(start), at(end), cancelled=cancelled)]


def plan(book: TripBook, now: str, default=80.0):
    return make_plan(book, at(now).replace(tzinfo=TZ), TZ, default, WINDOW, MIN_HOME_TIME, LOOKAHEAD)


# ---- repeats ----


def test_single_trip():
    book = TripBook()
    book.add(trip())
    assert listed(book) == ["12-16 07:00"]


def test_daily():
    book = TripBook()
    book.add(trip(days=ALL_DAYS, until="2026-12-19"))
    assert listed(book) == ["12-16 07:00", "12-17 07:00", "12-18 07:00", "12-19 07:00"]


def test_weekdays_skip_the_weekend():
    book = TripBook()
    book.add(trip(days=WEEKDAYS, until="2026-12-22"))
    assert listed(book) == ["12-16 07:00", "12-17 07:00", "12-18 07:00", "12-21 07:00", "12-22 07:00"]


def test_weekly_on_chosen_days_starts_on_the_first_matching_day():
    book = TripBook()
    book.add(trip(days=(0, 4), until="2026-12-28"))  # Monday and Friday, entered on a Wednesday
    assert listed(book) == ["12-18 07:00", "12-21 07:00", "12-25 07:00", "12-28 07:00"]


def test_open_end_and_range_limits():
    book = TripBook()
    book.add(trip(days=(2,)))
    assert listed(book, "2030-01-01T00:00", "2030-01-16T07:00") == ["01-02 07:00", "01-09 07:00"]


def test_rrule():
    assert Trip.from_input(trip()).rrule is None
    assert Trip.from_input(trip(days=ALL_DAYS)).rrule == "FREQ=DAILY"
    weekly = Trip.from_input(trip(days=(4, 0), until="2026-12-31"))
    assert weekly.rrule == "FREQ=WEEKLY;BYDAY=MO,FR;UNTIL=20261231T235959"


@pytest.mark.parametrize(
    ("kwargs", "key"),
    [
        ({"name": " "}, "name_missing"),
        ({"return_": "2026-12-16T07:00"}, "return_before_departure"),
        ({"return_": "2027-03-16T07:00"}, "trip_too_long"),
        ({"level": 0}, "invalid_level"),
        ({"level": 101}, "invalid_level"),
        ({"level": float("nan")}, "invalid_level"),
        ({"days": (7,)}, "invalid_days"),
        ({"until": "2026-12-20"}, "invalid_days"),
        ({"days": (2,), "until": "2026-12-15"}, "until_before_start"),
        ({"days": (0,), "until": "2026-12-18"}, "no_occurrence"),
    ],
)
def test_invalid_input(kwargs, key):
    with pytest.raises(TripError) as err:
        TripBook().add(trip(**kwargs))
    assert err.value.key == key


# ---- changes ----


@pytest.fixture
def weekly() -> tuple[TripBook, str]:
    book = TripBook()
    series = book.add(trip(return_="2026-12-16T17:00", days=(2,)))
    return book, series.uid


ALL_WEDNESDAYS = ["12-16 07:00", "12-23 07:00", "12-30 07:00", "01-06 07:00"]


def test_cancel_one_stays_visible_and_can_be_restored(weekly):
    book, uid = weekly
    book.cancel(uid, SCOPE_ONE, date(2026, 12, 23))
    assert listed(book) == ["12-16 07:00", "12-30 07:00", "01-06 07:00"]
    assert listed(book, cancelled=True) == ALL_WEDNESDAYS
    book.restore(uid, date(2026, 12, 23))
    assert listed(book) == ALL_WEDNESDAYS


def test_restore_keeps_earlier_changes(weekly):
    book, uid = weekly
    day = date(2026, 12, 23)
    book.edit(uid, trip("2026-12-23T09:00", "2026-12-23T17:00"), SCOPE_ONE, day)
    book.cancel(uid, SCOPE_ONE, day)
    book.restore(uid, day)
    assert "12-23 09:00" in listed(book)


def test_edit_one(weekly):
    book, uid = weekly
    book.edit(uid, trip("2026-12-24T09:30", "2026-12-24T12:00", 60, name="Late"), SCOPE_ONE, date(2026, 12, 23))
    assert listed(book) == ["12-16 07:00", "12-24 09:30", "12-30 07:00", "01-06 07:00"]
    occ = book.occurrences(at("2026-12-24T00:00"), at("2026-12-25T00:00"))[0]
    assert (occ.name, occ.level, occ.changed, occ.day) == ("Late", 60, True, date(2026, 12, 23))
    # back to the series' values = no change any more
    book.edit(uid, trip("2026-12-23T07:00", "2026-12-23T17:00"), SCOPE_ONE, date(2026, 12, 23))
    assert book.trips[uid].exceptions == {}


def test_moved_occurrence_is_found_where_it_is_now(weekly):
    book, uid = weekly
    book.edit(uid, trip("2027-02-01T08:00"), SCOPE_ONE, date(2026, 12, 23))
    assert listed(book, "2026-12-21T00:00", "2026-12-27T00:00") == []
    assert listed(book, "2027-02-01T00:00", "2027-02-02T00:00") == ["02-01 08:00"]


def test_edit_series_keeps_single_changes(weekly):
    book, uid = weekly
    book.edit(uid, trip("2026-12-23T09:00", "2026-12-23T17:00"), SCOPE_ONE, date(2026, 12, 23))
    book.cancel(uid, SCOPE_ONE, date(2026, 12, 30))
    book.edit(uid, trip("2026-12-16T06:30", "2026-12-16T16:00", 70, days=(2,)), SCOPE_ALL)
    assert listed(book) == ["12-16 06:30", "12-23 09:00", "01-06 06:30"]
    changed = book.occurrences(at("2026-12-23T00:00"), at("2026-12-24T00:00"))[0]
    # only the departure was changed for that day; level and return follow the series
    assert (changed.level, changed.return_) == (70, at("2026-12-23T16:00"))


def test_edit_series_to_another_weekday_drops_old_exceptions(weekly):
    book, uid = weekly
    book.cancel(uid, SCOPE_ONE, date(2026, 12, 23))
    book.edit(uid, trip(days=(3,)), SCOPE_ALL)
    assert listed(book) == ["12-17 07:00", "12-24 07:00", "12-31 07:00", "01-07 07:00"]


def test_kept_return_before_new_departure_is_dropped(weekly):
    book, uid = weekly
    book.edit(uid, trip("2026-12-23T16:00", "2026-12-23T17:00"), SCOPE_ONE, date(2026, 12, 23))
    book.edit(uid, trip(return_="2026-12-16T12:00", days=(2,)), SCOPE_ALL)
    occ = book.occurrences(at("2026-12-23T00:00"), at("2026-12-24T00:00"))[0]
    assert (occ.departure, occ.return_) == (at("2026-12-23T16:00"), None)


def test_edit_this_and_following(weekly):
    book, uid = weekly
    book.edit(uid, trip("2027-01-06T10:00"), SCOPE_ONE, date(2027, 1, 6))
    book.edit(uid, trip("2026-12-23T08:00", days=(2,)), SCOPE_FOLLOWING, date(2026, 12, 23))
    assert listed(book) == ["12-16 07:00", "12-23 08:00", "12-30 08:00", "01-06 10:00"]
    assert len(book.trips) == 2


def test_edit_following_from_the_first_replaces_the_series(weekly):
    book, uid = weekly
    book.edit(uid, trip("2026-12-16T08:00", days=(2,)), SCOPE_FOLLOWING, WED)
    assert len(book.trips) == 1
    assert listed(book)[0] == "12-16 08:00"


def test_edit_following_must_not_overlap_the_old_part(weekly):
    book, uid = weekly
    with pytest.raises(TripError) as err:
        book.edit(uid, trip("2026-12-20T08:00", days=(2,)), SCOPE_FOLLOWING, date(2026, 12, 23))
    assert err.value.key == "start_before_split"
    assert listed(book) == ALL_WEDNESDAYS


def test_cancel_following_also_removes_later_changed_ones(weekly):
    """HA's own calendar store leaves the changed occurrence behind: a departure nobody planned."""
    book, uid = weekly
    book.edit(uid, trip("2026-12-30T09:00"), SCOPE_ONE, date(2026, 12, 30))
    book.cancel(uid, SCOPE_FOLLOWING, date(2026, 12, 23))
    assert listed(book, cancelled=True) == ["12-16 07:00"]
    book.cancel(uid, SCOPE_FOLLOWING, WED)
    assert book.trips == {}


def test_cancel_series_and_single(weekly):
    book, uid = weekly
    single = book.add(trip("2026-12-19T07:00"))
    book.cancel(single.uid)
    book.cancel(uid, SCOPE_ALL)
    assert book.trips == {}


def test_single_to_series_and_back():
    book = TripBook()
    uid = book.add(trip()).uid
    book.edit(uid, trip(days=(2,)))
    book.cancel(uid, SCOPE_ONE, date(2026, 12, 23))
    book.edit(uid, trip("2026-12-23T07:00"))
    assert listed(book, cancelled=True) == ["12-23 07:00"]


def test_unknown_trip_or_day(weekly):
    book, uid = weekly
    for action in (
        lambda: book.cancel("nope"),
        lambda: book.cancel(uid, SCOPE_ONE, date(2026, 12, 24)),
        lambda: book.cancel(uid, SCOPE_ONE, None),
        lambda: book.restore(uid, date(2026, 12, 24)),
        lambda: book.edit(uid, trip(), SCOPE_ONE, date(2026, 12, 9)),
    ):
        with pytest.raises(TripError) as err:
            action()
        assert err.value.key == "not_found"


def test_storage_round_trip(weekly):
    book, uid = weekly
    book.edit(uid, trip("2026-12-24T09:30", None, 60, name="Spät"), SCOPE_ONE, date(2026, 12, 23))
    book.cancel(uid, SCOPE_ONE, date(2026, 12, 30))
    book.add(trip("2026-12-19T07:00", level=55.5))
    again = TripBook([Trip.from_dict(t.as_dict()) for t in book.trips.values()])
    assert again.trips == book.trips


# ---- clock changes (Berlin: 2027-03-28 and 2026-10-25) ----


def test_0700_stays_0700_over_both_clock_changes():
    for start, utc_hours in (("2027-03-26T07:00", [6, 6, 5, 5]), ("2026-10-23T07:00", [5, 5, 6, 6])):
        book = TripBook()
        book.add(trip(start, days=ALL_DAYS))
        first = at(start)
        found = book.occurrences(first, first + timedelta(days=3, minutes=1))
        instants = [to_instant(o.departure, TZ) for o in found]
        assert [f"{i.astimezone(TZ):%H:%M}" for i in instants] == ["07:00"] * 4
        assert [i.hour for i in instants] == utc_hours


def test_return_keeps_its_clock_time_over_the_change():
    book = TripBook()
    book.add(trip("2027-03-27T20:00", "2027-03-28T10:00"))
    occ = book.occurrences(at("2027-03-27T00:00"), at("2027-03-28T00:00"))[0]
    assert to_instant(occ.return_, TZ) - to_instant(occ.departure, TZ) == timedelta(hours=13)


def test_skipped_and_repeated_hour():
    assert to_instant(at("2027-03-28T02:30"), TZ).isoformat() == "2027-03-28T01:30:00+00:00"  # = 03:30
    assert to_instant(at("2026-10-25T02:30"), TZ).isoformat() == "2026-10-25T00:30:00+00:00"  # the earlier one


def test_next_departure_across_the_clock_change():
    book = TripBook()
    book.add(trip("2027-03-28T03:10"))
    before = make_plan(
        book, datetime(2027, 3, 28, 0, 59, tzinfo=UTC), TZ, 80, WINDOW, MIN_HOME_TIME, LOOKAHEAD
    )
    after = make_plan(book, datetime(2027, 3, 28, 1, 10, tzinfo=UTC), TZ, 80, WINDOW, MIN_HOME_TIME, LOOKAHEAD)
    assert before.next is not None
    assert after.next is None


def test_window_is_36_real_hours_over_the_clock_change():
    book = TripBook()
    book.add(trip("2027-03-27T21:00", level=40))
    book.add(trip("2027-03-29T01:30", level=90))  # 35.5 h after Saturday 13:00, although clocks say 36.5 h
    assert plan(book, "2027-03-27T13:00").needed_level == 90


# ---- next departure and charge level ----


def test_no_trip():
    result = plan(TripBook(), "2026-12-16T12:00")
    assert (result.next, result.needed_level, result.considered) == (None, None, ())


def test_default_level_and_departed_trip_is_skipped(weekly):
    book, _ = weekly
    assert plan(book, "2026-12-16T06:59").next.day == WED
    assert plan(book, "2026-12-16T07:00").next.day == date(2026, 12, 23)
    assert plan(book, "2026-12-16T06:59", default=75).needed_level == 75


def test_cancelled_and_moved_occurrences_count_correctly(weekly):
    book, uid = weekly
    book.cancel(uid, SCOPE_ONE, WED)
    assert plan(book, "2026-12-15T12:00").next.day == date(2026, 12, 23)
    book.edit(uid, trip("2026-12-18T11:00"), SCOPE_ONE, date(2026, 12, 23))
    assert plan(book, "2026-12-15T12:00").next.departure == at("2026-12-18T11:00")


def test_demanding_trip_tomorrow_is_charged_for_before_the_easy_one_today():
    book = TripBook()
    book.add(trip("2026-12-16T18:00", level=40, name="Shop"))
    book.add(trip("2026-12-17T18:00", level=90, name="Far"))
    result = plan(book, "2026-12-16T12:00")
    assert (result.next.name, result.needed_level, result.decisive.name) == ("Shop", 90, "Far")
    # out of the 36 h window: not yet
    assert plan(book, "2026-12-16T05:00").needed_level == 40


def test_easy_trip_tomorrow_does_not_lower_the_level():
    book = TripBook()
    book.add(trip("2026-12-16T18:00", level=90))
    book.add(trip("2026-12-17T07:00", level=40))
    assert plan(book, "2026-12-16T12:00").needed_level == 90


@pytest.mark.parametrize(("next_departure", "level"), [("2026-12-20T20:00", 90), ("2026-12-21T07:00", 40)])
def test_short_stop_at_home_after_a_long_trip(next_departure, level):
    """Friday to Sunday 18:00; 2 h at home are too short to charge, 13 h are enough."""
    book = TripBook()
    book.add(trip("2026-12-18T08:00", "2026-12-20T18:00", 40))
    book.add(trip(next_departure, level=90))
    assert plan(book, "2026-12-17T20:00").needed_level == level


def test_trip_far_ahead_is_found():
    book = TripBook()
    book.add(trip("2027-11-01T07:00"))
    assert plan(book, "2026-12-16T12:00").next is not None


def test_under_way(weekly):
    book, _ = weekly
    assert plan(book, "2026-12-16T06:00").under_way is None
    assert plan(book, "2026-12-16T12:00").under_way.return_ == at("2026-12-16T17:00")
    assert plan(book, "2026-12-16T17:00").under_way is None
