"""Binaersensoren."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import NasConfigEntry, NasCoordinator
from .entity import NasEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NasConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Binaersensoren anlegen."""
    coordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = [RaidProblem(coordinator)]
    for disk in coordinator.data.disks:
        entities += [SmartProblem(coordinator, disk), DiskActive(coordinator, disk)]
    async_add_entities(entities)


class RaidProblem(NasEntity, BinarySensorEntity):
    """An, sobald das RAID nicht vollstaendig ist."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: NasCoordinator) -> None:
        """Initialisieren."""
        super().__init__(coordinator, "raid_problem")

    @property
    def is_on(self) -> bool:
        """Problem vorhanden."""
        return self.coordinator.data.raid != "ok"


class SmartProblem(NasEntity, BinarySensorEntity):
    """An, wenn SMART die Platte nicht als PASSED meldet."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: NasCoordinator, disk: str) -> None:
        """Initialisieren."""
        super().__init__(coordinator, "smart_problem", disk)

    @property
    def is_on(self) -> bool | None:
        """Problem vorhanden, None wenn unbekannt."""
        disk = self.disk_data
        if disk is None or disk.health is None:
            return None
        return disk.health != "PASSED"


class DiskActive(NasEntity, BinarySensorEntity):
    """An, wenn die Platte laeuft; aus im Standby."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator: NasCoordinator, disk: str) -> None:
        """Initialisieren."""
        super().__init__(coordinator, "active", disk)

    @property
    def is_on(self) -> bool | None:
        """Platte laeuft."""
        disk = self.disk_data
        return None if disk is None else not disk.standby
