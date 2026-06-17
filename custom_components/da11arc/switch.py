"""Switch platform: DA11ARC ARC input mute."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import Da11arcConfigEntry
from .coordinator import Da11arcCoordinator
from .entity import Da11arcEntity
from .pyda11arc import Da11arcError


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Da11arcConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([Da11arcMuteSwitch(entry.runtime_data.coordinator)])


class Da11arcMuteSwitch(Da11arcEntity, SwitchEntity):
    """ARC input mute (on = audio muted)."""

    _attr_translation_key = "mute"
    _attr_device_class = SwitchDeviceClass.SWITCH
    _attr_icon = "mdi:volume-mute"

    def __init__(self, coordinator: Da11arcCoordinator) -> None:
        super().__init__(coordinator, "mute")

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data
        return None if data is None else data.mute

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set_mute(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set_mute(False)

    async def _set_mute(self, mute: bool) -> None:
        try:
            await self.coordinator.client.async_set_mute(mute)
        except Da11arcError as err:
            raise HomeAssistantError(f"Failed to set mute: {err}") from err
        self.coordinator.apply_optimistic(mute=mute)
