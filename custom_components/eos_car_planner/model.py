"""Trips, repeats and the choice of the next departure. Pure Python, no Home Assistant imports.

Times are stored as local wall-clock times without a time zone ("07:00 in this house"), so a 07:00 trip
stays at 07:00 when the clocks change. They become real instants only in `to_instant()`.

A repeating trip is one `Trip` with a set of weekdays. One occurrence is identified by the calendar day the
series puts it on (`day`), even if that occurrence was moved to another day or time.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from typing import Any
from uuid import uuid4

ALL_DAYS = (0, 1, 2, 3, 4, 5, 6)
RRULE_DAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")

# Fields one occurrence can change. A missing key means "as in the series".
OVERRIDE_FIELDS = ("name", "departure", "return", "level", "raise_limit")

# A trip away from home is assumed to last no longer than this.
MAX_TRIP = timedelta(days=60)

SCOPE_ONE = "one"
SCOPE_FOLLOWING = "following"
SCOPE_ALL = "all"
SCOPES = (SCOPE_ONE, SCOPE_FOLLOWING, SCOPE_ALL)


# day -> name of the public holiday, or None
type Holiday = Callable[[date], str | None]


def no_holiday(day: date) -> None:
    return None


class TripError(ValueError):
    """Invalid trip data or an unknown trip. `key` is the translation key for the card."""

    def __init__(self, key: str, message: str) -> None:
        super().__init__(message)
        self.key = key


def to_instant(local: datetime, tz: tzinfo) -> datetime:
    """Local wall-clock time -> UTC.

    UTC on purpose: Python compares and subtracts two times of the same zone by their wall clocks, which is
    wrong by an hour around a clock change.

    In the repeated hour (autumn) this is the first one, so the car is ready early rather than late. A time
    skipped in spring (02:30) moves to 03:30.
    """
    return local.replace(tzinfo=tz, fold=0).astimezone(UTC)


@dataclass(frozen=True)
class TripInput:
    """What the user enters for a trip (or for one occurrence, without `days` and `until`)."""

    name: str
    departure: datetime
    return_: datetime | None = None
    level: float | None = None  # None = the default level
    days: tuple[int, ...] = ()  # weekdays (0 = Monday); empty = a single trip
    until: date | None = None  # last day, inclusive
    raise_limit: bool = False  # raise the charge limit for it, if it needs more
    skip_holidays: bool = False  # only for a series

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise TripError("name_missing", "The trip needs a name")
        for value in (self.departure, self.return_):
            if value is not None and (value.tzinfo is not None or value.second or value.microsecond):
                raise TripError("invalid_time", "Times must be local, in whole minutes")
        if self.return_ is not None:
            if self.return_ <= self.departure:
                raise TripError("return_before_departure", "The return must be after the departure")
            if self.return_ - self.departure > MAX_TRIP:
                raise TripError("trip_too_long", "The return must be within 60 days")
        if self.level is not None and not 1 <= self.level <= 100:
            raise TripError("invalid_level", "The charge level must be between 1 and 100 %")
        if any(d not in ALL_DAYS for d in self.days) or len(set(self.days)) != len(self.days):
            raise TripError("invalid_days", "Weekdays must be unique numbers from 0 to 6")
        if self.until is not None:
            if not self.days:
                raise TripError("invalid_days", "Only a repeating trip has an end date")
            if self.until < self.departure.date():
                raise TripError("until_before_start", "The end date is before the first day")


@dataclass
class Trip:
    """A single trip, or a series with its changed and cancelled occurrences."""

    uid: str
    name: str
    departure: datetime  # of a series: first possible day + time of day
    duration: timedelta | None = None  # wall-clock time until the return
    level: float | None = None
    days: tuple[int, ...] = ()
    until: date | None = None
    raise_limit: bool = False
    skip_holidays: bool = False
    source: str | None = None  # the calendar entity it was read from; None = made in the card
    note: str | None = None  # a problem reading it, e.g. "level_unreadable"
    # day -> {"cancelled": True}, {"drive": True} (also on a public holiday) and/or changed OVERRIDE_FIELDS
    exceptions: dict[date, dict[str, Any]] = field(default_factory=dict)

    @classmethod
    def from_input(cls, data: TripInput, uid: str | None = None) -> Trip:
        trip = cls(
            uid=uid or uuid4().hex,
            name=data.name.strip(),
            departure=data.departure,
            duration=data.return_ - data.departure if data.return_ else None,
            level=data.level,
            days=tuple(sorted(data.days)),
            until=data.until,
            raise_limit=data.raise_limit,
            skip_holidays=data.skip_holidays and bool(data.days),
        )
        if trip.first_day is None:
            raise TripError("no_occurrence", "No day between the first and the last day matches")
        return trip

    @property
    def recurring(self) -> bool:
        return bool(self.days)

    @property
    def first_day(self) -> date | None:
        return next(self.days_between(self.departure.date(), self.until or date.max), None)

    def occurs_on(self, day: date) -> bool:
        """Is `day` one of the series' days (also when that occurrence is changed or cancelled)?"""
        start = self.departure.date()
        if not self.recurring:
            return day == start
        return start <= day and (self.until is None or day <= self.until) and day.weekday() in self.days

    def days_between(self, first: date, last: date) -> Iterator[date]:
        """The series' days from `first` to `last`, both inclusive."""
        start = self.departure.date()
        if not self.recurring:
            if first <= start <= last:
                yield start
            return
        day = max(first, start)
        last = min(last, self.until) if self.until else last
        while day <= last:
            if day.weekday() in self.days:
                yield day
            if day == date.max:
                return
            day += timedelta(days=1)

    def occurrence(self, day: date, holiday: Holiday = no_holiday) -> Occurrence:
        """The occurrence the series puts on `day`, with its changes.

        On a public holiday it is skipped, unless the user said "drive anyway" or changed that day by hand.
        """
        base = self.base_occurrence(day)
        change = self.exceptions.get(day)
        name = holiday(day) if self.recurring and self.skip_holidays else None
        if name:
            explicit = change and any(key in change for key in ("drive", *OVERRIDE_FIELDS))
            base = replace(base, holiday=name, skipped=not explicit)
        if not change:
            return base
        departure = change.get("departure", base.departure)
        return_ = change.get("return", base.return_)
        if return_ is not None and return_ <= departure:
            return_ = None  # a later change of the series can make the kept return impossible
        return replace(
            base,
            name=change.get("name", base.name),
            departure=departure,
            return_=return_,
            level=change.get("level", base.level),
            raise_limit=change.get("raise_limit", base.raise_limit),
            cancelled=change.get("cancelled", False),
            changed=any(key in change for key in OVERRIDE_FIELDS),
        )

    def base_occurrence(self, day: date) -> Occurrence:
        departure = datetime.combine(day, self.departure.time())
        return Occurrence(
            uid=self.uid,
            day=day,
            name=self.name,
            departure=departure,
            return_=departure + self.duration if self.duration else None,
            level=self.level,
            raise_limit=self.raise_limit,
            recurring=self.recurring,
            source=self.source,
            note=self.note,
        )

    def occurrences(self, start: datetime, end: datetime, holiday: Holiday = no_holiday) -> Iterator[Occurrence]:
        """Occurrences departing in [start, end) local time, cancelled and skipped ones included, in no fixed order."""
        for day in self.days_between(start.date(), end.date()):
            if day not in self.exceptions:
                occ = self.occurrence(day, holiday)
                if start <= occ.departure < end:
                    yield occ
        # changed occurrences may have moved into or out of the range
        for day in self.exceptions:
            occ = self.occurrence(day, holiday)
            if start <= occ.departure < end:
                yield occ

    @property
    def rrule(self) -> str | None:
        if not self.recurring:
            return None
        if self.days == ALL_DAYS:
            rule = "FREQ=DAILY"
        else:
            rule = "FREQ=WEEKLY;BYDAY=" + ",".join(RRULE_DAYS[d] for d in self.days)
        return rule + (f";UNTIL={self.until:%Y%m%d}T235959" if self.until else "")

    def prune(self) -> None:
        """Drop exceptions for days the series no longer has."""
        if not self.recurring:
            self.exceptions = {}
        self.exceptions = {d: c for d, c in self.exceptions.items() if c and self.occurs_on(d)}

    # ---- storage ----

    def as_dict(self) -> dict[str, Any]:
        extra = {key: value for key in ("source", "note") if (value := getattr(self, key))}
        return extra | {
            "uid": self.uid,
            "name": self.name,
            "departure": _dump(self.departure),
            "duration_min": int(self.duration.total_seconds() // 60) if self.duration else None,
            "level": self.level,
            "days": list(self.days),
            "until": self.until.isoformat() if self.until else None,
            "raise_limit": self.raise_limit,
            "skip_holidays": self.skip_holidays,
            "exceptions": {
                day.isoformat(): {k: _dump(v) for k, v in change.items()}
                for day, change in sorted(self.exceptions.items())
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Trip:
        exceptions = {}
        for day, change in data["exceptions"].items():
            change = dict(change)
            for key in ("departure", "return"):
                if change.get(key) is not None:
                    change[key] = datetime.fromisoformat(change[key])
            exceptions[date.fromisoformat(day)] = change
        return cls(
            uid=data["uid"],
            name=data["name"],
            departure=datetime.fromisoformat(data["departure"]),
            duration=timedelta(minutes=data["duration_min"]) if data["duration_min"] else None,
            level=data["level"],
            days=tuple(data["days"]),
            until=date.fromisoformat(data["until"]) if data["until"] else None,
            raise_limit=data.get("raise_limit", False),  # not stored before 0.3.0
            skip_holidays=data.get("skip_holidays", False),  # not stored before 0.4.0
            exceptions=exceptions,
            source=data.get("source"),
            note=data.get("note"),
        )


def _dump(value: Any) -> Any:
    return value.isoformat(timespec="minutes") if isinstance(value, datetime) else value


@dataclass(frozen=True)
class Occurrence:
    """One planned departure."""

    uid: str
    day: date
    name: str
    departure: datetime
    return_: datetime | None
    level: float | None
    recurring: bool
    cancelled: bool = False
    changed: bool = False
    raise_limit: bool = False
    holiday: str | None = None  # the public holiday on `day`, if the series skips holidays
    skipped: bool = False  # not driven because of it
    source: str | None = None  # the calendar it comes from
    note: str | None = None

    @property
    def off(self) -> bool:
        """Not driven."""
        return self.cancelled or self.skipped


class TripBook:
    """All trips, and the edits a user can make."""

    def __init__(self, trips: list[Trip] | None = None, holiday: Holiday = no_holiday) -> None:
        self.holiday = holiday
        self.trips: dict[str, Trip] = {trip.uid: trip for trip in trips or []}

    def _get(self, uid: str) -> Trip:
        """A trip to edit."""
        try:
            trip = self.trips[uid]
        except KeyError:
            raise TripError("not_found", "This trip no longer exists") from None
        if trip.source:
            raise TripError("calendar_trip", "This trip comes from a calendar; change it there")
        return trip

    @property
    def own(self) -> list[Trip]:
        """The trips made in the card (stored), without those read from calendars."""
        return [trip for trip in self.trips.values() if not trip.source]

    def calendar_trips(self, source: str) -> list[Trip]:
        return [trip for trip in self.trips.values() if trip.source == source]

    def set_calendar(self, source: str, trips: list[Trip]) -> None:
        """Replace the trips read from one calendar."""
        self.trips = {uid: trip for uid, trip in self.trips.items() if trip.source != source}
        self.trips.update({trip.uid: trip for trip in trips})

    def _get_day(self, uid: str, day: date | None) -> tuple[Trip, date]:
        trip = self._get(uid)
        if day is None or not trip.occurs_on(day):
            raise TripError("not_found", "This occurrence no longer exists")
        return trip, day

    def find(self, uid: str, day: date | str | None = None) -> Occurrence | None:
        """One occurrence; `day` is only needed for a series."""
        if (trip := self.trips.get(uid)) is None:
            return None
        if not trip.recurring:
            return trip.occurrence(trip.departure.date(), self.holiday)
        if isinstance(day, str):
            day = date.fromisoformat(day)
        return trip.occurrence(day, self.holiday) if day and trip.occurs_on(day) else None

    def add(self, data: TripInput) -> Trip:
        trip = Trip.from_input(data)
        self.trips[trip.uid] = trip
        return trip

    def edit(self, uid: str, data: TripInput, scope: str = SCOPE_ALL, day: date | None = None) -> str:
        """Change a single trip or a whole series, one occurrence, or an occurrence and all after it.

        Returns the uid the changed trips have now: "all after it" become a series of their own.

        Changes made to single occurrences survive an edit of their series, as long as the series still has
        that day.
        """
        trip = self._get(uid)
        if scope == SCOPE_ALL or not trip.recurring:
            new = Trip.from_input(data, uid)
            new.exceptions = dict(trip.exceptions)
            new.prune()
            self.trips[uid] = new
            return uid
        trip, day = self._get_day(uid, day)
        if scope == SCOPE_ONE:
            self._edit_one(trip, day, data)
            return uid
        if data.departure.date() < day:
            raise TripError("start_before_split", "The new first day is before the chosen trip")
        new = Trip.from_input(data)
        new.exceptions = {d: dict(c) for d, c in trip.exceptions.items() if d > day}
        new.prune()
        self._end_before(trip, day)
        self.trips[new.uid] = new
        return new.uid

    def _edit_one(self, trip: Trip, day: date, data: TripInput) -> None:
        if data.days or data.until:
            raise TripError("invalid_days", "One occurrence cannot repeat")
        base = trip.base_occurrence(day)
        new = {
            "name": data.name.strip(), "departure": data.departure, "return": data.return_, "level": data.level,
            "raise_limit": data.raise_limit,
        }
        old = {
            "name": base.name, "departure": base.departure, "return": base.return_, "level": base.level,
            "raise_limit": base.raise_limit,
        }
        change = {key: new[key] for key in OVERRIDE_FIELDS if new[key] != old[key]}
        if trip.skip_holidays and self.holiday(day):
            change["drive"] = True  # saved by hand, so it is a trip even when nothing differs from the series
        if change:
            trip.exceptions[day] = change
        else:
            trip.exceptions.pop(day, None)

    def cancel(self, uid: str, scope: str = SCOPE_ALL, day: date | None = None) -> None:
        """Delete a single trip or a series, or cancel occurrences. One cancelled occurrence stays visible."""
        trip = self._get(uid)
        if scope == SCOPE_ALL or not trip.recurring:
            del self.trips[uid]
            return
        trip, day = self._get_day(uid, day)
        if scope == SCOPE_ONE:
            trip.exceptions[day] = {**trip.exceptions.get(day, {}), "cancelled": True}
        else:
            self._end_before(trip, day)

    def restore(self, uid: str, day: date) -> None:
        """Undo the cancellation of one occurrence; its other changes are still there."""
        trip, day = self._get_day(uid, day)
        change = dict(trip.exceptions.get(day, {}))
        change.pop("cancelled", None)
        if change:
            trip.exceptions[day] = change
        else:
            trip.exceptions.pop(day, None)

    def drive(self, uid: str, day: date, drive: bool) -> None:
        """Drive on a public holiday although the series skips it, or undo that."""
        trip, day = self._get_day(uid, day)
        change = dict(trip.exceptions.pop(day, {}))
        change.pop("drive", None)
        if drive:
            change["drive"] = True
        if change:
            trip.exceptions[day] = change

    def _end_before(self, trip: Trip, day: date) -> None:
        trip.until = day - timedelta(days=1)
        if trip.first_day is None:
            del self.trips[trip.uid]
        else:
            trip.prune()

    def occurrences(self, start: datetime, end: datetime, *, off: bool = False) -> list[Occurrence]:
        """Trips departing in [start, end) local time, by departure; with `off` also cancelled and skipped ones."""
        found = (occ for trip in self.trips.values() for occ in trip.occurrences(start, end, self.holiday))
        return sorted(
            (occ for occ in found if off or not occ.off),
            key=lambda occ: (occ.departure, occ.name, occ.uid),
        )


@dataclass(frozen=True)
class Plan:
    """What the car has to be ready for."""

    next: Occurrence | None = None
    needed_level: float | None = None
    decisive: Occurrence | None = None  # the trip that sets needed_level
    considered: tuple[Occurrence, ...] = ()
    under_way: Occurrence | None = None  # departed, expected return still ahead


def raise_time(book: TripBook, occ: Occurrence, tz: tzinfo, window: timedelta, min_home_time: timedelta) -> datetime:
    """When the charge limit goes up for this trip: `window` before it, but not before the trip ahead of it has left.

    So an easier trip before it is charged as if this one did not exist. The exception: when the car is home for
    less than `min_home_time` between the two, the charge has to be there before the earlier trip.
    """
    start = to_instant(occ.departure, tz)
    seen = {(occ.uid, occ.day)}
    while True:
        before = None
        for span in (window + timedelta(hours=2), MAX_TRIP):  # the first one is nearly always enough
            end = start.astimezone(tz).replace(tzinfo=None)
            found = [
                o
                for o in book.occurrences(end - span, end + timedelta(hours=2))
                if (o.uid, o.day) not in seen and to_instant(o.departure, tz) <= start
            ]
            if found:
                before = max(found, key=lambda o: to_instant(o.departure, tz))
                break
        if before is None:
            return start - window
        left = to_instant(before.departure, tz)
        home = to_instant(before.return_, tz) if before.return_ else left
        if start - home >= min_home_time:
            return max(left, start - window)
        seen.add((before.uid, before.day))
        start = left


def make_plan(
    book: TripBook,
    now: datetime,
    tz: tzinfo,
    default_level: float,
    window: timedelta,
    min_home_time: timedelta,
    lookahead: timedelta,
    limit: float | None = None,
) -> Plan:
    """Next departure and the charge level needed for it.

    EOS takes one deadline per car. The deadline is always the next departure. The level is the highest one of
    - the next trip,
    - every other trip departing within `window` from now,
    - every trip departing before the car has been home for `min_home_time` after the last of those (only if
      that one's return is known).
    So a demanding trip tomorrow is already charged for before an easy trip today, but only up to `limit`, the
    charge limit without a raise: above it, a trip counts from its `raise_time()` on.
    """
    now = now.astimezone(UTC)
    local_now = now.astimezone(tz).replace(tzinfo=None)

    def departing(after: datetime, before: datetime) -> list[Occurrence]:
        """Trips with after < departure <= before, compared as real instants."""
        # An hour or two of margin, because wall-clock times jump when the clocks change.
        start = after.astimezone(tz).replace(tzinfo=None) - timedelta(hours=2)
        end = before.astimezone(tz).replace(tzinfo=None) + timedelta(hours=2)
        return [o for o in book.occurrences(start, end) if after < to_instant(o.departure, tz) <= before]

    under_way = None
    for occ in book.occurrences(local_now - MAX_TRIP, local_now + timedelta(hours=2)):
        if occ.return_ and to_instant(occ.departure, tz) <= now < to_instant(occ.return_, tz):
            under_way = occ  # the latest departure wins

    window_end = now + window
    considered = departing(now, window_end)
    if not considered:
        # usually found within two weeks; look further only when needed
        considered = (departing(now, now + timedelta(days=14)) or departing(now, now + lookahead))[:1]
    if not considered:
        return Plan(under_way=under_way)
    last = considered[-1]
    if last.return_:
        after = max(window_end, to_instant(last.departure, tz))
        home_long_enough = to_instant(last.return_, tz) + min_home_time
        if home_long_enough > after:
            considered += departing(after, home_long_enough - timedelta(minutes=1))

    def level(occ: Occurrence) -> float:
        wanted = default_level if occ.level is None else occ.level
        if limit is None or wanted <= limit or occ is considered[0]:
            return wanted
        return wanted if raise_time(book, occ, tz, window, min_home_time) <= now else limit

    decisive = max(considered, key=level)  # the earliest one when equal
    return Plan(considered[0], level(decisive), decisive, tuple(considered), under_way)
