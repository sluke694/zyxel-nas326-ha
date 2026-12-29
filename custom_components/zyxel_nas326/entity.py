"""Gemeinsame Basis."""

from __future__ import annotations

from homeassistant.const import CONF_HOST
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import NasCoordinator
from .parser import DiskData


class NasEntity(CoordinatorEntity[NasCoordinator]):
    """Entitaet der NAS, optional fuer eine Platte."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: NasCoordinator, key: str, disk: str | None = None
    ) -> None:
        """Initialisieren."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._disk = disk
        self._attr_translation_key = key
        self._attr_unique_id = "_".join(filter(None, (entry.entry_id, disk, key)))
        if disk:
            self._attr_translation_placeholders = {"disk": disk}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="NAS326",
            manufacturer="Zyxel",
            model="NAS326",
            configuration_url=f"http://{entry.data[CONF_HOST]}",
        )

    @property
    def disk_data(self) -> DiskData | None:
        """Daten der zugehoerigen Platte."""
        return self.coordinator.data.disks.get(self._disk) if self._disk else None

    @property
    def available(self) -> bool:
        """Verfuegbar, solange NAS und Platte antworten."""
        return super().available and (not self._disk or self.disk_data is not None)
