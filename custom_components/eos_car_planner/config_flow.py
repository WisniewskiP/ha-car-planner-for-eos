"""Setup and options: which entities give the default charge level and the charge limits, and where the plan goes."""

from __future__ import annotations

from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    CountrySelector,
    CountrySelectorConfig,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
    TimeSelector,
)

from .calendar_trips import clean_marker
from .const import (
    CONF_ARRIVAL_TIME,
    CONF_AUTO_RAISE,
    CONF_CALENDAR_MARKER,
    CONF_CALENDARS,
    CONF_CAR_LIMIT_ENTITY,
    CONF_COUNTRY,
    CONF_DEFAULT_LEVEL_ENTITY,
    CONF_EOS_CAR,
    CONF_EOS_URL,
    CONF_EZ_DEPARTURE,
    CONF_EZ_LEVEL,
    CONF_EZ_SCHEDULE,
    CONF_FALLBACK_TIME,
    CONF_HAND_LIMIT,
    CONF_HOME_ENTITY,
    CONF_LENGTH_PRESETS,
    CONF_LEVEL_PRESETS,
    CONF_MAX_LEVEL_ENTITY,
    CONF_MIN_LEVEL,
    CONF_OUTPUT,
    CONF_PLUGGED_ENTITY,
    CONF_REGION,
    CONF_WARN,
    DEFAULT_ARRIVAL_TIME,
    DEFAULT_FALLBACK_TIME,
    DEFAULT_LENGTH_PRESETS,
    DEFAULT_LEVEL_PRESETS,
    DEFAULT_MIN_LEVEL,
    DOMAIN,
    EZ_DOMAIN,
    EZ_KEYS,
    NAME,
    OUTPUT_EOS,
    OUTPUT_EZ,
    OUTPUT_SENSORS,
    OUTPUTS,
)
from .presets import parse_lengths, parse_levels
from .public_holidays import NATIONWIDE, countries, regions

READABLE = EntitySelector(EntitySelectorConfig(domain=["input_number", "number", "sensor"]))
SETTABLE = EntitySelector(EntitySelectorConfig(domain=["input_number", "number"]))
CLEARABLE = (
    CONF_DEFAULT_LEVEL_ENTITY, CONF_CAR_LIMIT_ENTITY, CONF_MAX_LEVEL_ENTITY, CONF_HAND_LIMIT, CONF_COUNTRY,
    CONF_LEVEL_PRESETS, CONF_LENGTH_PRESETS, CONF_CALENDARS, CONF_CALENDAR_MARKER,
)
PRESETS = {
    CONF_LEVEL_PRESETS: DEFAULT_LEVEL_PRESETS,
    CONF_LENGTH_PRESETS: DEFAULT_LENGTH_PRESETS,
}
CLEARABLE_EOS = (CONF_EOS_CAR, CONF_HOME_ENTITY, CONF_PLUGGED_ENTITY)
SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_DEFAULT_LEVEL_ENTITY): READABLE,
        vol.Optional(CONF_CAR_LIMIT_ENTITY): SETTABLE,
        vol.Optional(CONF_MAX_LEVEL_ENTITY): SETTABLE,
        vol.Optional(CONF_HAND_LIMIT): NumberSelector(
            NumberSelectorConfig(min=1, max=100, step=1, unit_of_measurement="%", mode=NumberSelectorMode.BOX)
        ),
        vol.Required(CONF_WARN, default=True): BooleanSelector(),
        vol.Required(CONF_AUTO_RAISE, default=False): BooleanSelector(),
        vol.Optional(CONF_COUNTRY): CountrySelector(CountrySelectorConfig(countries=countries())),
        # no default: an emptied field means "no buttons"
        vol.Optional(CONF_LEVEL_PRESETS): TextSelector(),
        vol.Optional(CONF_LENGTH_PRESETS): TextSelector(),
        vol.Optional(CONF_CALENDARS): EntitySelector(
            EntitySelectorConfig(domain="calendar", multiple=True, exclude_entities=[f"calendar.{DOMAIN}_trips"])
        ),
        vol.Optional(CONF_CALENDAR_MARKER): TextSelector(),  # no default; needed with calendars, see _errors()
        vol.Required(CONF_OUTPUT, default=OUTPUT_SENSORS): SelectSelector(
            SelectSelectorConfig(options=OUTPUTS, translation_key=CONF_OUTPUT, mode=SelectSelectorMode.LIST)
        ),
    }
)
FALLBACK = {vol.Required(CONF_FALLBACK_TIME, default=DEFAULT_FALLBACK_TIME): TimeSelector()}
EOS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EOS_URL): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
        vol.Optional(CONF_EOS_CAR): TextSelector(),
        vol.Required(CONF_MIN_LEVEL, default=DEFAULT_MIN_LEVEL): NumberSelector(
            NumberSelectorConfig(min=0, max=100, step=1, unit_of_measurement="%", mode=NumberSelectorMode.BOX)
        ),
        **FALLBACK,
        vol.Required(CONF_ARRIVAL_TIME, default=DEFAULT_ARRIVAL_TIME): TimeSelector(),
        vol.Optional(CONF_HOME_ENTITY): EntitySelector(
            EntitySelectorConfig(domain=["device_tracker", "person", "binary_sensor"])
        ),
        vol.Optional(CONF_PLUGGED_ENTITY): EntitySelector(EntitySelectorConfig(domain=["binary_sensor", "sensor"])),
    }
)
EZ_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EZ_SCHEDULE): EntitySelector(EntitySelectorConfig(domain="select")),
        vol.Required(CONF_EZ_DEPARTURE): EntitySelector(EntitySelectorConfig(domain="text")),
        vol.Required(CONF_EZ_LEVEL): EntitySelector(EntitySelectorConfig(domain="number")),
        **FALLBACK,
    }
)


def _errors(user_input: dict[str, Any] | None) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not user_input:
        return errors
    if user_input[CONF_AUTO_RAISE] and not user_input.get(CONF_CAR_LIMIT_ENTITY):
        errors[CONF_AUTO_RAISE] = "car_limit_needed"
    marker = clean_marker(user_input.get(CONF_CALENDAR_MARKER))
    if user_input.get(CONF_CALENDARS) and not marker:
        errors[CONF_CALENDAR_MARKER] = "calendar_marker_needed"
    if marker and (len(marker) > 20 or any(c in marker for c in ":\n")):
        errors[CONF_CALENDAR_MARKER] = "invalid_calendar_marker"
    for key, parse, error in (
        (CONF_LEVEL_PRESETS, parse_levels, "invalid_level_presets"),
        (CONF_LENGTH_PRESETS, parse_lengths, "invalid_length_presets"),
    ):
        try:
            parse(user_input.get(key))
        except ValueError:
            errors[key] = error
    return errors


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


async def _eos_cars(hass: HomeAssistant, url: str) -> list[str] | None:
    """The car devices EOS knows; None if EOS cannot be reached."""
    try:
        async with async_get_clientsession(hass).get(
            f"{url.rstrip('/')}/v1/config/devices/electric_vehicles", timeout=aiohttp.ClientTimeout(total=10)
        ) as response:
            if response.status != 200:
                return None
            cars = await response.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError):
        return None
    return sorted(cars) if isinstance(cars, dict) else None


async def _eos_errors(hass: HomeAssistant, user_input: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    """Errors and placeholders; fills in the car when EOS has only one."""
    cars = await _eos_cars(hass, user_input[CONF_EOS_URL])
    if cars is None:
        return {CONF_EOS_URL: "cannot_connect"}, {"cars": "-"}
    names = {"cars": ", ".join(cars) or "-"}
    if not user_input.get(CONF_EOS_CAR) and len(cars) == 1:
        user_input[CONF_EOS_CAR] = cars[0]
    if user_input.get(CONF_EOS_CAR) not in cars:
        return {CONF_EOS_CAR: "car_not_found" if cars else "no_car"}, names
    return {}, names


def _ez_suggestions(hass: HomeAssistant) -> dict[str, str]:
    """Energiezentrale's single-goal entities, if it is installed."""
    found = {}
    for entry in er.async_get(hass).entities.values():
        if entry.platform != EZ_DOMAIN:
            continue
        for conf, key in EZ_KEYS.items():
            if entry.unique_id.endswith(f"_{key}") and entry.unique_id.count("_") == key.count("_") + 1:
                found.setdefault(conf, entry.entity_id)
    return found


def _ez_errors(hass: HomeAssistant, user_input: dict[str, Any]) -> dict[str, str]:
    return {conf: "entity_missing" for conf in EZ_KEYS if hass.states.get(user_input[conf]) is None}


def _region_errors(user_input: dict[str, Any] | None) -> dict[str, str]:
    return {CONF_REGION: "region_needed"} if user_input is not None and not user_input.get(CONF_REGION) else {}


class _OutputSteps:
    """The steps after the first one, the same in setup and options: where the plan goes, then the region."""

    hass: HomeAssistant
    _settings: dict[str, Any]

    @property
    def _current(self) -> dict[str, Any]:
        return {}

    async def _async_next_step(self) -> ConfigFlowResult:
        output = self._settings.get(CONF_OUTPUT, OUTPUT_SENSORS)
        if output == OUTPUT_EOS:
            return await self.async_step_eos()
        if output == OUTPUT_EZ:
            return await self.async_step_energiezentrale()
        return await self.async_step_region()

    def _suggested(self, schema: vol.Schema, extra: dict[str, Any] | None = None) -> vol.Schema:
        values = {**(extra or {}), **{k: v for k, v in self._current.items() if v is not None}}
        return self.add_suggested_values_to_schema(schema, values)  # type: ignore[attr-defined]

    async def async_step_eos(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        names = {"cars": "-"}
        if user_input is not None:
            user_input = {**dict.fromkeys(CLEARABLE_EOS), **user_input}
            errors, names = await _eos_errors(self.hass, user_input)
            if not errors:
                self._settings.update(user_input)
                return await self.async_step_region()
        return self.async_show_form(  # type: ignore[attr-defined]
            step_id="eos",
            data_schema=self.add_suggested_values_to_schema(EOS_SCHEMA, user_input)  # type: ignore[attr-defined]
            if user_input
            else self._suggested(EOS_SCHEMA),
            errors=errors,
            description_placeholders=names,
        )

    async def async_step_energiezentrale(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _ez_errors(self.hass, user_input)
            if not errors:
                self._settings.update(user_input)
                return await self.async_step_region()
        return self.async_show_form(  # type: ignore[attr-defined]
            step_id="energiezentrale",
            data_schema=self.add_suggested_values_to_schema(EZ_SCHEMA, user_input)  # type: ignore[attr-defined]
            if user_input
            else self._suggested(EZ_SCHEMA, _ez_suggestions(self.hass)),
            errors=errors,
        )


class EosCarPlannerConfigFlow(_OutputSteps, ConfigFlow, domain=DOMAIN):
    """One entry, no account."""

    VERSION = 1
    _settings: dict[str, Any]

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = _errors(user_input)
        if user_input is not None and not errors:
            self._settings = {CONF_COUNTRY: None, CONF_LEVEL_PRESETS: "", CONF_LENGTH_PRESETS: "", **user_input}
            return await self._async_next_step()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                SCHEMA, user_input or {CONF_COUNTRY: self.hass.config.country, **PRESETS}
            ),
            errors=errors,
        )

    async def async_step_region(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        schema = await _region_schema(self.hass, self._settings[CONF_COUNTRY])
        errors = _region_errors(user_input)
        if schema and (user_input is None or errors):
            return self.async_show_form(step_id="region", data_schema=schema, errors=errors)
        return self.async_create_entry(title=NAME, data={**self._settings, **(user_input or {})})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> EosCarPlannerOptionsFlow:
        return EosCarPlannerOptionsFlow()


class EosCarPlannerOptionsFlow(_OutputSteps, OptionsFlowWithReload):
    """The same settings, changed later."""

    _settings: dict[str, Any]

    @property
    def _current(self) -> dict[str, Any]:
        return {CONF_COUNTRY: self.hass.config.country, **PRESETS, **self.config_entry.data, **self.config_entry.options}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = _errors(user_input)
        if user_input is not None and not errors:
            # Keep a cleared field as "none", otherwise the value from the first setup would come back.
            self._settings = {**dict.fromkeys(CLEARABLE), **user_input}
            return await self._async_next_step()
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
