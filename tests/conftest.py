"""Fixtures."""

import logging

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eos_car_planner.const import DOMAIN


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
    """The planner with a car limit and a maximum of its own, not set up yet."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Car Planner for EOS",
        data={
            "default_level_entity": "input_number.car_for_eos_departure_soc",
            "car_limit_entity": "number.my_car_charge_limit",
            "max_level_entity": "input_number.car_for_eos_max_soc",
        },
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def ws(hass, hass_ws_client, hass_access_token, berlin, entry):
    """Send a command to the set-up planner; returns the whole answer."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    login = hass.auth.async_validate_access_token(hass_access_token)

    async def send(command: str, **data):
        # a new connection and token each time: both expire when the clock jumps
        client = await hass_ws_client(hass, hass.auth.async_create_access_token(login))
        await client.send_json_auto_id({"type": f"eos_car_planner/{command}", **data})
        answer = await client.receive_json()
        await client.close()
        await hass.async_block_till_done()
        return answer

    return send
