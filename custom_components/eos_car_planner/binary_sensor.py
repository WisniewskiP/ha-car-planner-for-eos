"""Warning: a trip needs more than the car may be charged to."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import TripEntity
from .manager import TripManager, EosCarPlannerConfigEntry


async def async_setup_entry(
    hass: HomeAssistant, entry: EosCarPlannerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([ChargeLimitTooLow(entry.runtime_data)])


class ChargeLimitTooLow(TripEntity, BinarySensorEntity):
    """On while a trip of the next 14 days needs more than the lowest charge limit."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, manager: TripManager) -> None:
        super().__init__(manager, "binary_sensor", "charge_limit_too_low")

    @property
    def is_on(self) -> bool:
        return bool(self.manager.over_limit)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        limit = self.manager.limits.normal
        return {
            "limit": limit.level if limit else None,
            "limit_entity": limit.entity_id if limit else None,
            "trips": [self.describe(occ) for occ in self.manager.over_limit],
        }
