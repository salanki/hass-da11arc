"""Number platform: DA11ARC ARC input volume (0-100)."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import Da11arcConfigEntry
from .const import VOLUME_MAX, VOLUME_MIN, VOLUME_STEP
from .coordinator import Da11arcCoordinator
from .entity import Da11arcEntity
from .pyda11arc import Da11arcError


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Da11arcConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([Da11arcVolumeNumber(entry.runtime_data.coordinator)])


class Da11arcVolumeNumber(Da11arcEntity, NumberEntity):
    """ARC input volume (0 = mute level, 100 = 0 dB)."""

    _attr_translation_key = "volume"
    _attr_mode = NumberMode.SLIDER
    _attr_native_min_value = VOLUME_MIN
    _attr_native_max_value = VOLUME_MAX
    _attr_native_step = VOLUME_STEP
    _attr_icon = "mdi:volume-high"

    def __init__(self, coordinator: Da11arcCoordinator) -> None:
        super().__init__(coordinator, "volume")

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data
        return None if data is None else data.volume

    async def async_set_native_value(self, value: float) -> None:
        volume = int(round(value))
        try:
            await self.coordinator.client.async_set_volume(volume)
        except (Da11arcError, ValueError) as err:
            raise HomeAssistantError(f"Failed to set volume: {err}") from err
        self.coordinator.apply_optimistic(volume=volume)
