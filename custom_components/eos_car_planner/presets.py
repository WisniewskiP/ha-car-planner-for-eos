"""Quick choices in the trip dialog: charge levels and trip lengths, set in the settings as short text. Pure Python."""

from __future__ import annotations

import re

MAX_PRESETS = 8
MAX_LENGTH_MINUTES = 60 * 24 * 60  # a trip lasts at most 60 days
UNITS = {"m": 1, "min": 1, "h": 60, "d": 60 * 24}
LENGTH = re.compile(r"^(\d+)\s*(min|m|h|d)$")


def _items(text: str | None) -> list[str]:
    return [item.strip().lower() for item in (text or "").replace(";", ",").split(",") if item.strip()]


def parse_levels(text: str | None) -> list[int]:
    """"60, 70, 80" or "60 %, 70 %" -> [60, 70, 80]. Empty: no buttons. ValueError if not valid."""
    levels = []
    for item in _items(text):
        number = item.rstrip("%").strip()
        if not number.isdigit() or not 1 <= int(number) <= 100:
            raise ValueError(item)
        levels.append(int(number))
    if len(levels) > MAX_PRESETS:
        raise ValueError("too many")
    return sorted(set(levels))


def parse_lengths(text: str | None) -> list[int]:
    """"2h, 4h, 1d" -> minutes [120, 240, 1440]; also "90m" or "90 min". Empty: no buttons. ValueError if not valid."""
    lengths = []
    for item in _items(text):
        match = LENGTH.match(item)
        if not match:
            raise ValueError(item)
        minutes = int(match.group(1)) * UNITS[match.group(2)]
        if not 1 <= minutes <= MAX_LENGTH_MINUTES:
            raise ValueError(item)
        lengths.append(minutes)
    if len(lengths) > MAX_PRESETS:
        raise ValueError("too many")
    return sorted(set(lengths))
