"""Regelmaessige Abfrage."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging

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
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .client import NasAuthError, NasError, NasHostKeyError, async_fetch
from .const import CONF_HOST_KEY, DEFAULT_INTERVAL, DOMAIN
from .parser import NasData

_LOGGER = logging.getLogger(__name__)

type NasConfigEntry = ConfigEntry[NasCoordinator]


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

    async def _async_update_data(self) -> NasData:
        conf = self.config_entry.data
        try:
            data = await async_fetch(
                conf[CONF_HOST],
                conf[CONF_PORT],
                conf[CONF_USERNAME],
                conf[CONF_PASSWORD],
                conf[CONF_HOST_KEY],
            )
        except (NasAuthError, NasHostKeyError) as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except NasError as err:
            raise UpdateFailed(str(err)) from err

        for name, disk in data.disks.items():
            old = self.data.disks.get(name) if self.data else None
            if disk.standby and old:
                disk.health = old.health
                disk.values = old.values

        if data.uptime is not None:
            boot = dt_util.utcnow().replace(microsecond=0) - timedelta(
                seconds=int(data.uptime)
            )
            if not self.last_boot or abs(boot - self.last_boot) > timedelta(minutes=2):
                self.last_boot = boot
        return data
