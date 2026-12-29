"""Einrichtung ueber die Oberflaeche."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .client import NasAuthError, NasError, async_fetch, async_get_host_key
from .const import (
    CONF_HOST_KEY,
    DEFAULT_INTERVAL,
    DOMAIN,
    MAX_INTERVAL,
    MIN_INTERVAL,
)

PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_PORT, default=22): int,
        vol.Required(CONF_USERNAME, default="root"): str,
        vol.Required(CONF_PASSWORD): PASSWORD,
    }
)


async def _async_check(data: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """Verbindung pruefen; liefert Daten mit Host-Schluessel und Fehlercode."""
    try:
        key = await async_get_host_key(data[CONF_HOST], data[CONF_PORT])
        data = {**data, CONF_HOST_KEY: key}
        result = await async_fetch(
            data[CONF_HOST],
            data[CONF_PORT],
            data[CONF_USERNAME],
            data[CONF_PASSWORD],
            key,
        )
    except NasAuthError:
        return data, "invalid_auth"
    except NasError:
        return data, "cannot_connect"
    awake = [disk for disk in result.disks.values() if not disk.standby]
    if awake and not any(disk.values for disk in awake):
        return data, "no_smart"
    return data, None


class NasConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtungsdialog."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> NasOptionsFlow:
        """Einstellungen."""
        return NasOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Zugangsdaten abfragen."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._async_abort_entries_match({CONF_HOST: user_input[CONF_HOST]})
            data, error = await _async_check(user_input)
            if error is None:
                return self.async_create_entry(title="NAS326", data=data)
            errors["base"] = error
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Zugangsdaten nachtraeglich aendern."""
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            if user_input[CONF_HOST] != entry.data[CONF_HOST]:
                self._async_abort_entries_match({CONF_HOST: user_input[CONF_HOST]})
            data, error = await _async_check(user_input)
            if error is None:
                return self.async_update_reload_and_abort(entry, data=data)
            errors["base"] = error
        # Das gespeicherte Passwort wird nicht vorausgefuellt.
        shown = user_input or {
            k: v for k, v in entry.data.items() if k != CONF_PASSWORD
        }
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, shown),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Passwort falsch oder Host-Schluessel geaendert."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Passwort neu abfragen und neuen Host-Schluessel uebernehmen."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            data, error = await _async_check({**entry.data, **user_input})
            if error is None:
                return self.async_update_reload_and_abort(entry, data=data)
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD}),
            errors=errors,
        )


class NasOptionsFlow(OptionsFlowWithReload):
    """Abfrageintervall einstellen."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Einstellungen anzeigen und speichern."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_INTERVAL)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SCAN_INTERVAL, default=current): vol.All(
                        int, vol.Range(min=MIN_INTERVAL, max=MAX_INTERVAL)
                    )
                }
            ),
        )
