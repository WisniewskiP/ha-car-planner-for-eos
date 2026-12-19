"""Setup and options: which entities give the default charge level and the charge limits."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    CountrySelector,
    CountrySelectorConfig,
    EntitySelector,
    EntitySelectorConfig,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_AUTO_RAISE,
    CONF_CAR_LIMIT_ENTITY,
    CONF_COUNTRY,
    CONF_DEFAULT_LEVEL_ENTITY,
    CONF_MAX_LEVEL_ENTITY,
    CONF_REGION,
    CONF_WARN,
    DOMAIN,
)
from .public_holidays import NATIONWIDE, countries, regions

READABLE = EntitySelector(EntitySelectorConfig(domain=["input_number", "number", "sensor"]))
SETTABLE = EntitySelector(EntitySelectorConfig(domain=["input_number", "number"]))
CLEARABLE = (CONF_DEFAULT_LEVEL_ENTITY, CONF_CAR_LIMIT_ENTITY, CONF_MAX_LEVEL_ENTITY, CONF_COUNTRY)
SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_DEFAULT_LEVEL_ENTITY): READABLE,
        vol.Optional(CONF_CAR_LIMIT_ENTITY): SETTABLE,
        vol.Optional(CONF_MAX_LEVEL_ENTITY): SETTABLE,
        vol.Required(CONF_WARN, default=True): BooleanSelector(),
        vol.Required(CONF_AUTO_RAISE, default=False): BooleanSelector(),
        vol.Optional(CONF_COUNTRY): CountrySelector(CountrySelectorConfig(countries=countries())),
    }
)


def _errors(user_input: dict[str, Any] | None) -> dict[str, str]:
    if user_input and user_input[CONF_AUTO_RAISE] and not user_input.get(CONF_CAR_LIMIT_ENTITY):
        return {CONF_AUTO_RAISE: "car_limit_needed"}
    return {}


async def _region_schema(hass: HomeAssistant, country: str | None) -> vol.Schema | None:
    """The question for the region; None if the country has none. Nothing is preselected: we cannot know it."""
    options = await hass.async_add_import_executor_job(regions, country) if country else []
    if not options:
        return None
    nationwide = "Nur bundesweite Feiertage" if hass.config.language.startswith("de") else "Only nationwide holidays"
    return vol.Schema(
        {
            # Not "Required": the frontend would preselect the first option, and the question could be missed.
            vol.Optional(CONF_REGION): SelectSelector(
                SelectSelectorConfig(
                    options=[{"value": NATIONWIDE, "label": nationwide}, *options], mode=SelectSelectorMode.DROPDOWN
                )
            )
        }
    )


def _region_errors(user_input: dict[str, Any] | None) -> dict[str, str]:
    return {CONF_REGION: "region_needed"} if user_input is not None and not user_input.get(CONF_REGION) else {}


class EosCarPlannerConfigFlow(ConfigFlow, domain=DOMAIN):
    """One entry, no account."""

    VERSION = 1
    _settings: dict[str, Any]

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = _errors(user_input)
        if user_input is not None and not errors:
            self._settings = {CONF_COUNTRY: None, **user_input}
            return await self.async_step_region()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input or {CONF_COUNTRY: self.hass.config.country}),
            errors=errors,
        )

    async def async_step_region(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        schema = await _region_schema(self.hass, self._settings[CONF_COUNTRY])
        errors = _region_errors(user_input)
        if schema and (user_input is None or errors):
            return self.async_show_form(step_id="region", data_schema=schema, errors=errors)
        return self.async_create_entry(title="EOS Car Planner", data={**self._settings, **(user_input or {})})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> EosCarPlannerOptionsFlow:
        return EosCarPlannerOptionsFlow()


class EosCarPlannerOptionsFlow(OptionsFlowWithReload):
    """The same settings, changed later."""

    _settings: dict[str, Any]

    @property
    def _current(self) -> dict[str, Any]:
        return {CONF_COUNTRY: self.hass.config.country, **self.config_entry.data, **self.config_entry.options}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = _errors(user_input)
        if user_input is not None and not errors:
            # Keep a cleared field as "none", otherwise the value from the first setup would come back.
            self._settings = {**dict.fromkeys(CLEARABLE), **user_input}
            return await self.async_step_region()
        current = user_input or self._current
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, {k: v for k, v in current.items() if v is not None}),
            errors=errors,
        )

    async def async_step_region(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        country = self._settings[CONF_COUNTRY]
        schema = await _region_schema(self.hass, country)
        errors = _region_errors(user_input)
        if schema and (user_input is None or errors):
            if country == self._current[CONF_COUNTRY] and self._current.get(CONF_REGION):
                schema = self.add_suggested_values_to_schema(schema, self._current)
            return self.async_show_form(step_id="region", data_schema=schema, errors=errors)
        return self.async_create_entry(data={**self._settings, CONF_REGION: None, **(user_input or {})})
