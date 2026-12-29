"""Zyxel NAS326 per SSH auslesen."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import NasConfigEntry, NasCoordinator, get_store

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: NasConfigEntry) -> bool:
    """Einrichten."""
    coordinator = NasCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NasConfigEntry) -> bool:
    """Entladen."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: NasConfigEntry) -> None:
    """Gespeicherte Werte beim Entfernen loeschen."""
    await get_store(hass, entry.entry_id).async_remove()
