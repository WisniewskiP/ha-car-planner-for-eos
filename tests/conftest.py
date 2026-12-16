"""Fixtures."""

import logging

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.trip_planner.const import DOMAIN


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/ in every test."""
    yield


@pytest.fixture(autouse=True)
def no_deprecation_reports(caplog):
    """Fail on HA's frame-helper reports ("Detected that custom integration ...")."""
    caplog.set_level(logging.WARNING)
    yield
    reports = [r.getMessage() for r in caplog.records if "Detected that custom integration" in r.getMessage()]
    assert not reports, reports


@pytest.fixture
async def berlin(hass):
    """The house is in Berlin."""
    await hass.config.async_set_time_zone("Europe/Berlin")


@pytest.fixture
def entry(hass) -> MockConfigEntry:
    """The planner with the production settings, not set up yet."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Trip planner",
        data={
            "default_level_entity": "input_number.car_for_eos_departure_soc",
            "limit_entities": ["number.my_car_charge_limit", "input_number.car_for_eos_max_soc"],
        },
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def ws(hass, hass_ws_client, berlin, entry):
    """Send a command to the set-up planner; returns the whole answer."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)

    async def send(command: str, **data):
        await client.send_json_auto_id({"type": f"trip_planner/{command}", **data})
        answer = await client.receive_json()
        await hass.async_block_till_done()
        return answer

    send.client = client
    return send
