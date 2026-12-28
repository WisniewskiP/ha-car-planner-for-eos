"""Trips from calendar events. Pure Python, no Home Assistant imports.

An event is a trip if a line of its description starts with the marker word and a colon, in any case:
"Car:", "car: 80", "CAR: 80 %", "Car: 90 % +". The number is the charge level (none: the default level),
a "+" at the end raises the charge limit for this trip. The title is not read.

The event's start is the departure, its end the return. An all-day event departs at `departure_time` on its
first day and is back at `arrival_time` on its last day.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
import hashlib
import html
import re
from typing import Any

from .model import MAX_TRIP, Trip

VALUE = re.compile(r"^(?:(\d{1,3}(?:[.,]\d+)?)\s*%?)?\s*(\+)?$")
TAGS = re.compile(r"<[^>]+>")
LINE_BREAKS = re.compile(r"<br\s*/?>|</p>|</div>|</li>", re.IGNORECASE)

NOTE_LEVEL = "level_unreadable"  # a trip anyway, with the default level: when unsure, charge
DEFAULT_NAME = "Calendar"


@dataclass(frozen=True)
class Marker:
    level: float | None  # None = the default level
    raise_limit: bool
    unreadable: bool = False


def clean_marker(word: str | None) -> str:
    """The setting as the user typed it, without a colon: "Car:" -> "Car"."""
    return (word or "").strip().rstrip(":").strip()


def find_marker(description: str | None, word: str) -> Marker | None:
    """The first marker line of a description, or None if it has none."""
    word = clean_marker(word)
    if not description or not word:
        return None
    if "<" in description:  # some calendars give HTML
        description = TAGS.sub("", LINE_BREAKS.sub("\n", description))
    description = html.unescape(description)  # "&nbsp;" also comes without any tag
    pattern = re.compile(rf"^\s*{re.escape(word)}\s*:(.*)$", re.IGNORECASE)
    for line in description.splitlines():
        if not (found := pattern.match(line)):
            continue
        rest = found.group(1).strip()
        if value := VALUE.match(rest):
            level = float(value.group(1).replace(",", ".")) if value.group(1) else None
            if level is None or 1 <= level <= 100:
                return Marker(level, bool(value.group(2)))
        return Marker(None, False, unreadable=True)
    return None


def _local(value: Any, tz: tzinfo) -> datetime | date:
    """An event time ('2026-12-21T07:00:00+01:00', or '2026-12-21' all day) -> local wall clock or a date."""
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        return value
    else:
        text = str(value)
        if len(text) == 10:
            return date.fromisoformat(text)
        parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(tz).replace(tzinfo=None)
    return parsed.replace(second=0, microsecond=0)


def event_trip(
    source: str,
    event: dict[str, Any],
    word: str,
    tz: tzinfo,
    departure_time: time,
    arrival_time: time,
) -> Trip | None:
    """The trip an event stands for, or None if it is not marked (or has no usable start)."""
    marker = find_marker(event.get("description"), word)
    if marker is None or event.get("start") is None:
        return None
    try:
        start = _local(event["start"], tz)
        end = _local(event["end"], tz) if event.get("end") is not None else None
    except (TypeError, ValueError):
        return None
    if isinstance(start, datetime):
        departure = start
        back = end if isinstance(end, datetime) else None
    else:
        departure = datetime.combine(start, departure_time)
        last = end - timedelta(days=1) if isinstance(end, date) and not isinstance(end, datetime) else start
        back = datetime.combine(max(last, start), arrival_time)
    if back is not None and not departure < back <= departure + MAX_TRIP:
        back = None  # zero length or too long: the return is not known
    raw = f"{source}|{event['start']}"
    return Trip(
        uid="cal" + hashlib.sha1(raw.encode()).hexdigest()[:16],
        name=(event.get("summary") or "").strip() or DEFAULT_NAME,
        departure=departure,
        duration=back - departure if back else None,
        level=marker.level,
        raise_limit=marker.raise_limit,
        source=source,
        note=NOTE_LEVEL if marker.unreadable else None,
    )


def calendar_trips(
    source: str,
    events: list[dict[str, Any]],
    word: str,
    tz: tzinfo,
    departure_time: time,
    arrival_time: time,
) -> list[Trip]:
    """All marked events of one calendar. Two events starting at the same time get different ids."""
    trips: list[Trip] = []
    seen: dict[str, int] = {}
    for event in events:
        if (trip := event_trip(source, event, word, tz, departure_time, arrival_time)) is None:
            continue
        count = seen.get(trip.uid, 0)
        seen[trip.uid] = count + 1
        if count:
            trip.uid = f"{trip.uid}x{count}"
        trips.append(trip)
    return trips
