"""Base entity for the Blustream DA11ARC integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
    format_mac,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import Da11arcCoordinator


class Da11arcEntity(CoordinatorEntity[Da11arcCoordinator]):
    """Common device wiring for all DA11ARC entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: Da11arcCoordinator, key: str) -> None:
        super().__init__(coordinator)
        mac = format_mac(coordinator.info.mac)
        self._attr_unique_id = f"{mac}_{key}"

    @property
    def device_info(self) -> DeviceInfo:
        info = self.coordinator.info
        mac = format_mac(info.mac)
        return DeviceInfo(
            identifiers={(DOMAIN, mac)},
            connections={(CONNECTION_NETWORK_MAC, mac)},
            name=info.name,
            manufacturer=info.manufacturer,
            model=info.model,
            sw_version=info.firmware,
        )
