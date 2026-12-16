"""Setup and options: which entities give the default charge level and the charge limits."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import callback
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig

from .const import (
    CONF_DEFAULT_LEVEL_ENTITY,
    CONF_LIMIT_ENTITIES,
    DEFAULT_LEVEL_ENTITY,
    DEFAULT_LIMIT_ENTITIES,
    DOMAIN,
)

NUMBERS = ["input_number", "number", "sensor"]
SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_DEFAULT_LEVEL_ENTITY): EntitySelector(EntitySelectorConfig(domain=NUMBERS)),
        vol.Optional(CONF_LIMIT_ENTITIES): EntitySelector(EntitySelectorConfig(domain=NUMBERS, multiple=True)),
    }
)


class TripPlannerConfigFlow(ConfigFlow, domain=DOMAIN):
    """One entry, no account."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="Trip planner", data=user_input)
        suggested: dict[str, Any] = {
            CONF_LIMIT_ENTITIES: [e for e in DEFAULT_LIMIT_ENTITIES if self.hass.states.get(e)]
        }
        if self.hass.states.get(DEFAULT_LEVEL_ENTITY):
            suggested[CONF_DEFAULT_LEVEL_ENTITY] = DEFAULT_LEVEL_ENTITY
        return self.async_show_form(
            step_id="user", data_schema=self.add_suggested_values_to_schema(SCHEMA, suggested)
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> TripPlannerOptionsFlow:
        return TripPlannerOptionsFlow()


class TripPlannerOptionsFlow(OptionsFlowWithReload):
    """The same two settings, changed later."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            # Keep a cleared field as "none", otherwise the value from the first setup would come back.
            return self.async_create_entry(
                data={
                    CONF_DEFAULT_LEVEL_ENTITY: user_input.get(CONF_DEFAULT_LEVEL_ENTITY),
                    CONF_LIMIT_ENTITIES: user_input.get(CONF_LIMIT_ENTITIES, []),
                }
            )
        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, {k: v for k, v in current.items() if v}),
        )
