"""What EOS needs: next departure, charge level and expected return."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .entity import TripEntity
from .manager import TripManager, EosCarPlannerConfigEntry
from .model import to_instant
from .outputs import STATES


async def async_setup_entry(
    hass: HomeAssistant, entry: EosCarPlannerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    manager = entry.runtime_data
    entities: list[SensorEntity] = [NextDeparture(manager), NeededLevel(manager), ExpectedReturn(manager)]
    if manager.sender:
        entities.append(Delivery(manager))
    else:  # "Home Assistant sensors": nothing is sent, so no delivery to show, not even an unavailable one
        registry = er.async_get(hass)
        if entity_id := registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_delivery"):
            registry.async_remove(entity_id)
    async_add_entities(entities)


class NextDeparture(TripEntity, SensorEntity):
    """Next departure. `unknown` with status "ok" means: no trip planned."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, manager: TripManager) -> None:
        super().__init__(manager, "sensor", "next_departure")

    @property
    def native_value(self) -> datetime | None:
        trip = self.manager.plan.next
        return to_instant(trip.departure, dt_util.get_default_time_zone()) if trip else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        trip = self.manager.plan.next
        # The EOS package relies on "status": without it, "no trips" and "planner broken" look the same.
        manager = self.manager
        attributes = {"status": manager.status, "trip": trip.name if trip else None}
        if manager.calendars:  # ok, failing (its last known trips are used) or not_read
            attributes["calendars"] = {entity: manager.calendar.state(entity) for entity in manager.calendars}
        return attributes


class NeededLevel(TripEntity, SensorEntity):
    """Charge level to reach by the next departure; see make_plan() for which trips count."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_suggested_display_precision = 0

    def __init__(self, manager: TripManager) -> None:
        super().__init__(manager, "sensor", "needed_charge_level")

    @property
    def native_value(self) -> float | None:
        return self.manager.plan.needed_level

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        plan = self.manager.plan
        return {
            "decisive_trip": self.describe(plan.decisive) if plan.decisive else None,
            "considered_trips": [self.describe(occ) for occ in plan.considered],
        }


class ExpectedReturn(TripEntity, SensorEntity):
    """Return of the trip under way, otherwise of the next trip."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, manager: TripManager) -> None:
        super().__init__(manager, "sensor", "expected_return")

    @property
    def native_value(self) -> datetime | None:
        trip = self.manager.plan.under_way or self.manager.plan.next
        if trip is None or trip.return_ is None:
            return None
        return to_instant(trip.return_, dt_util.get_default_time_zone())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        trip = self.manager.plan.under_way or self.manager.plan.next
        return {"under_way": self.manager.plan.under_way is not None, "trip": trip.name if trip else None}


class Delivery(TripEntity, SensorEntity):
    """Whether the goal reaches EOS or Energiezentrale. Only with "Send the plan to" set to one of them."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STATES

    def __init__(self, manager: TripManager) -> None:
        super().__init__(manager, "sensor", "delivery")

    @property
    def native_value(self) -> str:
        return self.manager.sender.state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.manager.sender.as_attributes()
