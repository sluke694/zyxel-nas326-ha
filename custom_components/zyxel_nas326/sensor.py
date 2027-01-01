"""Sensoren."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfInformation,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import NasConfigEntry, NasCoordinator
from .entity import NasEntity

MEASUREMENT = SensorStateClass.MEASUREMENT
DIAGNOSTIC = EntityCategory.DIAGNOSTIC


@dataclass(frozen=True, kw_only=True)
class NasSensorDescription(SensorEntityDescription):
    """Sensor der NAS."""

    value: Callable[[NasCoordinator], Any]


NAS_SENSORS = (
    NasSensorDescription(
        key="raid",
        device_class=SensorDeviceClass.ENUM,
        options=["ok", "degraded", "rebuild"],
        value=lambda c: c.data.raid,
    ),
    NasSensorDescription(
        key="used",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.TERABYTES,
        state_class=MEASUREMENT,
        suggested_display_precision=2,
        value=lambda c: c.data.used_tb,
    ),
    NasSensorDescription(
        key="free",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.TERABYTES,
        state_class=MEASUREMENT,
        suggested_display_precision=2,
        value=lambda c: c.data.free_tb,
    ),
    NasSensorDescription(
        key="used_pct",
        native_unit_of_measurement=PERCENTAGE,
        state_class=MEASUREMENT,
        icon="mdi:harddisk",
        value=lambda c: c.data.used_pct,
    ),
    NasSensorDescription(
        key="ram",
        native_unit_of_measurement=PERCENTAGE,
        state_class=MEASUREMENT,
        icon="mdi:memory",
        value=lambda c: c.data.ram_pct,
    ),
    NasSensorDescription(
        key="load",
        state_class=MEASUREMENT,
        icon="mdi:chip",
        value=lambda c: c.data.load,
    ),
    NasSensorDescription(
        key="chip_temp",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=MEASUREMENT,
        value=lambda c: c.data.chip_temp,
    ),
    NasSensorDescription(
        key="last_boot",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=DIAGNOSTIC,
        value=lambda c: c.last_boot,
    ),
    NasSensorDescription(
        key="last_poll",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=DIAGNOSTIC,
        value=lambda c: c.last_poll,
    ),
)

DISK_SENSORS = (
    SensorEntityDescription(
        key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=MEASUREMENT,
    ),
    SensorEntityDescription(
        key="reallocated", state_class=MEASUREMENT, icon="mdi:alert-circle-outline"
    ),
    SensorEntityDescription(
        key="pending", state_class=MEASUREMENT, icon="mdi:alert-circle-outline"
    ),
    SensorEntityDescription(
        key="uncorrectable", state_class=MEASUREMENT, icon="mdi:alert-circle-outline"
    ),
    SensorEntityDescription(
        key="crc_errors",
        state_class=MEASUREMENT,
        entity_category=DIAGNOSTIC,
        icon="mdi:cable-data",
    ),
    SensorEntityDescription(
        key="hours",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NasConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sensoren anlegen."""
    coordinator = entry.runtime_data
    async_add_entities(NasSensor(coordinator, d) for d in NAS_SENSORS)
    async_add_entities(
        DiskSensor(coordinator, d, disk)
        for disk in coordinator.data.disks
        for d in DISK_SENSORS
    )


class NasSensor(NasEntity, SensorEntity):
    """Wert der NAS."""

    entity_description: NasSensorDescription

    def __init__(
        self, coordinator: NasCoordinator, description: NasSensorDescription
    ) -> None:
        """Initialisieren."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        """Die letzte Abfrage bleibt auch bei einem Ausfall sichtbar."""
        return self.entity_description.key == "last_poll" or super().available

    @property
    def native_value(self) -> Any:
        """Aktueller Wert."""
        return self.entity_description.value(self.coordinator)


class DiskSensor(NasEntity, SensorEntity):
    """SMART-Wert einer Platte."""

    def __init__(
        self,
        coordinator: NasCoordinator,
        description: SensorEntityDescription,
        disk: str,
    ) -> None:
        """Initialisieren."""
        super().__init__(coordinator, description.key, disk)
        self.entity_description = description

    @property
    def native_value(self) -> int | None:
        """Aktueller Wert."""
        disk = self.disk_data
        return disk.values.get(self.entity_description.key) if disk else None
