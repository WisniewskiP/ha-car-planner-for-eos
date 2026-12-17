"""Setup and options: which entities give the default charge level and the charge limits."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import callback
from homeassistant.helpers.selector import BooleanSelector, EntitySelector, EntitySelectorConfig

from .const import (
    CONF_AUTO_RAISE,
    CONF_CAR_LIMIT_ENTITY,
    CONF_DEFAULT_LEVEL_ENTITY,
    CONF_MAX_LEVEL_ENTITY,
    CONF_WARN,
    DOMAIN,
)

READABLE = EntitySelector(EntitySelectorConfig(domain=["input_number", "number", "sensor"]))
SETTABLE = EntitySelector(EntitySelectorConfig(domain=["input_number", "number"]))
ENTITIES = (CONF_DEFAULT_LEVEL_ENTITY, CONF_CAR_LIMIT_ENTITY, CONF_MAX_LEVEL_ENTITY)
SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_DEFAULT_LEVEL_ENTITY): READABLE,
        vol.Optional(CONF_CAR_LIMIT_ENTITY): SETTABLE,
        vol.Optional(CONF_MAX_LEVEL_ENTITY): SETTABLE,
        vol.Required(CONF_WARN, default=True): BooleanSelector(),
        vol.Required(CONF_AUTO_RAISE, default=False): BooleanSelector(),
    }
)


def _errors(user_input: dict[str, Any] | None) -> dict[str, str]:
    if user_input and user_input[CONF_AUTO_RAISE] and not user_input.get(CONF_CAR_LIMIT_ENTITY):
        return {CONF_AUTO_RAISE: "car_limit_needed"}
    return {}


class EosCarPlannerConfigFlow(ConfigFlow, domain=DOMAIN):
    """One entry, no account."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = _errors(user_input)
        if user_input is not None and not errors:
            return self.async_create_entry(title="EOS Car Planner", data=user_input)
        return self.async_show_form(
            step_id="user", data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input or {}), errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> EosCarPlannerOptionsFlow:
        return EosCarPlannerOptionsFlow()


class EosCarPlannerOptionsFlow(OptionsFlowWithReload):
    """The same settings, changed later."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = _errors(user_input)
        if user_input is not None and not errors:
            # Keep a cleared field as "none", otherwise the value from the first setup would come back.
            return self.async_create_entry(data={**dict.fromkeys(ENTITIES), **user_input})
        current = user_input or {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, {k: v for k, v in current.items() if v is not None}),
            errors=errors,
        )
