"""Discovery and polling for a single Blustream DA11ARC."""

from __future__ import annotations

import logging
from dataclasses import replace

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DEFAULT_SCAN_INTERVAL, DOMAIN
from .pyda11arc import (
    Da11arcClient,
    Da11arcConnectionError,
    Da11arcError,
    Da11arcInfo,
    Da11arcStatus,
)

_LOGGER = logging.getLogger(__name__)


async def async_discover(client: Da11arcClient) -> tuple[Da11arcInfo, Da11arcStatus]:
    """Read identity and initial state from a single ``STATUS`` round-trip."""
    status = await client.async_get_status()
    info = Da11arcInfo(
        mac=status.mac,
        name=status.name,
        firmware=status.firmware,
        ip=status.ip,
    )
    return info, status


class Da11arcCoordinator(DataUpdateCoordinator[Da11arcStatus]):
    """Polls DA11ARC state via STATUS; owns the client."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: Da11arcClient,
        info: Da11arcInfo,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{info.mac}",
            update_interval=DEFAULT_SCAN_INTERVAL,
            always_update=False,
        )
        self.client = client
        self.info = info

    async def _async_update_data(self) -> Da11arcStatus:
        try:
            return await self.client.async_get_status()
        except Da11arcConnectionError as err:
            raise UpdateFailed(str(err)) from err
        except Da11arcError as err:
            raise UpdateFailed(f"invalid status response: {err}") from err

    def apply_optimistic(self, **fields: object) -> None:
        """Reflect a just-issued change immediately (no in-place mutation)."""
        if self.data is None:
            return
        self.async_set_updated_data(replace(self.data, **fields))
