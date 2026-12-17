"""The trips as a read-only calendar, for HA's own Calendar page. Editing happens in the card."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .entity import TripEntity
from .manager import TripManager, EosCarPlannerConfigEntry
from .model import MAX_TRIP, Occurrence, to_instant

NO_RETURN_LENGTH = timedelta(minutes=30)


async def async_setup_entry(
    hass: HomeAssistant, entry: EosCarPlannerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([TripCalendar(entry.runtime_data)])


class TripCalendar(TripEntity, CalendarEntity):
    """Trips without a known return are shown as 30 minutes long."""

    def __init__(self, manager: TripManager) -> None:
        super().__init__(manager, "calendar", "trips")

    @property
    def event(self) -> CalendarEvent | None:
        trip = self.manager.plan.under_way or self.manager.plan.next
        return self._event(trip) if trip else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        # a departure before the range can reach into it
        events = [self._event(occ) for occ in self.manager.occurrences(start_date - MAX_TRIP, end_date)]
        return [event for event in events if event.end > start_date and event.start < end_date]

    def _event(self, occ: Occurrence) -> CalendarEvent:
        tz = dt_util.get_default_time_zone()
        start = dt_util.as_local(to_instant(occ.departure, tz))
        end = dt_util.as_local(to_instant(occ.return_, tz)) if occ.return_ else start + NO_RETURN_LENGTH
        trip = self.manager.book.trips.get(occ.uid)
        return CalendarEvent(
            summary=occ.name,
            start=start,
            end=max(end, start + timedelta(minutes=1)),
            description=f"🔋 {self.manager.level(occ):.0f} %",
            uid=occ.uid,
            recurrence_id=f"{occ.day:%Y%m%d}" if occ.recurring else None,
            rrule=trip.rrule if trip else None,
        )
