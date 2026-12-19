"""Quick choices in the trip dialog: charge levels and trip lengths from the settings."""

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType

from custom_components.eos_car_planner.const import DOMAIN
from custom_components.eos_car_planner.presets import parse_lengths, parse_levels


def test_levels():
    assert parse_levels("60, 70, 80") == [60, 70, 80]
    assert parse_levels("80 %;60%,  70") == [60, 70, 80]
    assert parse_levels("") == parse_levels(None) == []
    for wrong in ("0", "101", "sixty", "60.5", ",".join(str(n) for n in range(10, 100, 10))):
        with pytest.raises(ValueError):
            parse_levels(wrong)


def test_lengths():
    assert parse_lengths("2h, 4h, 1d") == [120, 240, 1440]
    assert parse_lengths("90m, 30 min, 2 D") == [30, 90, 2880]
    assert parse_lengths(" ") == []
    for wrong in ("2", "2x", "0h", "61d", "1.5h"):
        with pytest.raises(ValueError):
            parse_lengths(wrong)


async def test_the_card_gets_the_presets(hass, ws, entry):
    result = (await ws("list", start="2026-12-16", end="2026-12-17"))["result"]
    assert (result["level_presets"], result["length_presets"]) == ([60, 70, 80], [120, 240, 1440])  # defaults
    hass.config_entries.async_update_entry(entry, options={"level_presets": "90", "length_presets": ""})
    result = (await ws("list", start="2026-12-16", end="2026-12-17"))["result"]
    assert (result["level_presets"], result["length_presets"]) == ([90], [])  # emptied: no buttons


async def test_settings_check_the_presets(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    suggested = {str(k): k.description["suggested_value"] for k in result["data_schema"].schema if k.description}
    assert (suggested["level_presets"], suggested["length_presets"]) == ("60, 70, 80", "2h, 4h, 1d")
    base = {"warn": True, "auto_raise": False}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**base, "level_presets": "60, 120", "length_presets": "2 hours"}
    )
    assert result["errors"] == {"level_presets": "invalid_level_presets", "length_presets": "invalid_length_presets"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**base, "level_presets": "75"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert (result["data"]["level_presets"], result["data"]["length_presets"]) == ("75", "")
