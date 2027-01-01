"""Regelmaessige Abfrage."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .client import NasAuthError, NasError, NasHostKeyError, async_fetch
from .const import CONF_HOST_KEY, DEFAULT_INTERVAL, DOMAIN
from .parser import NasData

_LOGGER = logging.getLogger(__name__)

SAVE_DELAY = 300

type NasConfigEntry = ConfigEntry[NasCoordinator]


def get_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Speicher fuer die letzten SMART-Werte."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}")


class NasCoordinator(DataUpdateCoordinator[NasData]):
    """Fragt die NAS ab und merkt sich Werte schlafender Platten."""

    config_entry: NasConfigEntry

    def __init__(self, hass: HomeAssistant, entry: NasConfigEntry) -> None:
        """Initialisieren."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                minutes=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_INTERVAL)
            ),
        )
        self.last_boot: datetime | None = None
        self.last_poll: datetime | None = None
        self._store = get_store(hass, entry.entry_id)
        self._last: dict[str, Any] = {}
        self._woken: set[str] = set()

    async def _async_setup(self) -> None:
        """Letzte SMART-Werte laden."""
        self._last = await self._store.async_load() or {}

    async def _async_fetch(self, wake: Iterable[str] = ()) -> NasData:
        conf = self.config_entry.data
        try:
            return await async_fetch(
                conf[CONF_HOST],
                conf[CONF_PORT],
                conf[CONF_USERNAME],
                conf[CONF_PASSWORD],
                conf[CONF_HOST_KEY],
                wake,
            )
        except (NasAuthError, NasHostKeyError) as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except NasError as err:
            raise UpdateFailed(str(err)) from err

    async def _async_update_data(self) -> NasData:
        data = await self._async_fetch()

        # Schlaeft eine Platte, von der noch nie Werte vorlagen, wird sie
        # genau einmal geweckt. Danach gelten im Standby die letzten Werte.
        wake = {
            name
            for name, disk in data.disks.items()
            if disk.standby and name not in self._last and name not in self._woken
        }
        if wake:
            self._woken |= wake
            data = await self._async_fetch(wake)

        for name, disk in data.disks.items():
            if disk.standby:
                old = self._last.get(name, {})
                disk.health = old.get("health")
                disk.values = dict(old.get("values", {}))
            elif disk.values:
                self._last[name] = {"health": disk.health, "values": disk.values}
        self._store.async_delay_save(lambda: self._last, SAVE_DELAY)

        if data.uptime is not None:
            boot = dt_util.utcnow().replace(microsecond=0) - timedelta(
                seconds=int(data.uptime)
            )
            if not self.last_boot or abs(boot - self.last_boot) > timedelta(minutes=2):
                self.last_boot = boot
        self.last_poll = dt_util.utcnow().replace(microsecond=0)
        return data
