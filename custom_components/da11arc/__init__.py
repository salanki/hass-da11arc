"""The Blustream DA11ARC integration."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TypeAlias

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import DEFAULT_PORT
from .coordinator import Da11arcCoordinator, async_discover
from .pyda11arc import Da11arcClient, Da11arcConnectionError, Da11arcError

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
]


@dataclass
class Da11arcRuntimeData:
    client: Da11arcClient
    coordinator: Da11arcCoordinator


Da11arcConfigEntry: TypeAlias = ConfigEntry[Da11arcRuntimeData]


async def async_setup_entry(hass: HomeAssistant, entry: Da11arcConfigEntry) -> bool:
    client = Da11arcClient(
        entry.data[CONF_HOST],
        entry.data.get(CONF_PORT, DEFAULT_PORT),
    )
    try:
        info, status = await async_discover(client)
    except (Da11arcConnectionError, Da11arcError) as err:
        await client.async_close()
        raise ConfigEntryNotReady(str(err)) from err

    coordinator = Da11arcCoordinator(hass, client, info)
    coordinator.async_set_updated_data(status)

    try:
        entry.runtime_data = Da11arcRuntimeData(client=client, coordinator=coordinator)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        await client.async_close()
        raise
    return True


async def async_unload_entry(hass: HomeAssistant, entry: Da11arcConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.client.async_close()
    return unload_ok
