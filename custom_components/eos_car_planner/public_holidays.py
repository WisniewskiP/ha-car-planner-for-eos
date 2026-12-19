"""Public holidays, from the `holidays` library that Home Assistant's own Holiday and Workday integrations use."""

from __future__ import annotations

from datetime import date
from functools import cache
from typing import Any

from holidays import HolidayBase, country_holidays, list_supported_countries

NATIONWIDE = "nationwide"  # stored when the user wants only the holidays of the whole country


def countries() -> list[str]:
    return sorted(list_supported_countries(include_aliases=False))


def regions(country: str) -> list[dict[str, str]]:
    """Select options of a country's regions. Reads files: run it in the executor."""
    codes = list_supported_countries(include_aliases=False).get(country, [])
    if not codes:
        return []
    names = country_holidays(country).get_subdivision_aliases()
    found = [{"value": code, "label": f"{', '.join(names[code])} ({code})" if names.get(code) else code} for code in codes]
    return sorted(found, key=lambda option: option["label"])


class PublicHolidays:
    """The holidays of one place: call it with a day to get the holiday's name, or None."""

    def __init__(self, country: str, region: str | None, language: str) -> None:
        """Reads files: create it in the executor. Raises NotImplementedError for an unknown country or region."""
        self.country = country
        self.region = region
        subdivision = None if region in (None, NATIONWIDE) else region
        known = country_holidays(country, subdiv=subdivision)
        options: dict[str, Any] = {}
        match = next((x for x in known.supported_languages or () if x.split("_")[0] == language.split("-")[0]), None)
        if match:
            options["language"] = match
        self._holidays: HolidayBase = country_holidays(country, subdiv=subdivision, **options)
        self.name = cache(self._name)
        self.name(date.today())  # loads everything it needs from disk

    def _name(self, day: date) -> str | None:
        return self._holidays.get(day)
