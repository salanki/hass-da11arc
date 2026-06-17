"""Diagnostic sensors: temperature and uptime (boot time)."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import Da11arcConfigEntry
from .const import UPTIME_TOLERANCE
from .coordinator import Da11arcCoordinator
from .entity import Da11arcEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Da11arcConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        [
            Da11arcTemperatureSensor(coordinator),
            Da11arcUptimeSensor(coordinator),
        ]
    )


class Da11arcTemperatureSensor(Da11arcEntity, SensorEntity):
    """Device temperature in degrees Celsius."""

    _attr_translation_key = "temperature"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: Da11arcCoordinator) -> None:
        super().__init__(coordinator, "temperature")

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data
        return None if data is None else data.temperature_c


class Da11arcUptimeSensor(Da11arcEntity, SensorEntity):
    """Device boot time, derived from the reported uptime.

    Reports a stable boot timestamp rather than an ever-incrementing duration.
    The derivation ``now - uptime`` jitters by a few seconds between polls, so
    the value is only updated when it shifts beyond ``UPTIME_TOLERANCE``.
    """

    _attr_translation_key = "uptime"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: Da11arcCoordinator) -> None:
        super().__init__(coordinator, "uptime")
        self._boot_time: datetime | None = None

    @property
    def native_value(self) -> datetime | None:
        data = self.coordinator.data
        if data is None or data.uptime_seconds is None:
            return self._boot_time
        boot_time = dt_util.utcnow() - timedelta(seconds=data.uptime_seconds)
        if (
            self._boot_time is None
            or abs(boot_time - self._boot_time) > UPTIME_TOLERANCE
        ):
            self._boot_time = boot_time
        return self._boot_time
