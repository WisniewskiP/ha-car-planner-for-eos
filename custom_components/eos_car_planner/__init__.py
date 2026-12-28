"""Car Planner for EOS: car trips that tell EOS when the car must be charged, and how far."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import CARD_FILE, CARD_URL, DOMAIN, NAME, OLD_NAME, VERSION
from .manager import TripManager, EosCarPlannerConfigEntry
from .websocket import async_register_commands

PLATFORMS = [Platform.BINARY_SENSOR, Platform.CALENDAR, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the card and register its commands, once per start."""
    path = Path(__file__).parent / "frontend" / CARD_FILE
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(path), cache_headers=False)])
    frontend.add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}")
    async_register_commands(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: EosCarPlannerConfigEntry) -> bool:
    if entry.title == OLD_NAME:  # a title the user chose stays
        hass.config_entries.async_update_entry(entry, title=NAME)
    manager = TripManager(hass, entry)
    await manager.async_start()
    entry.runtime_data = manager
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EosCarPlannerConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: EosCarPlannerConfigEntry) -> None:
    """Nobody would set raised limits back later, so try it now, and say so if it fails. The trips stay stored."""
    await TripManager(hass, entry).async_set_back_for_good()
