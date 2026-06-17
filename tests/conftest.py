from __future__ import annotations

import pytest
from homeassistant.const import CONF_HOST, CONF_PORT
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.da11arc.const import DOMAIN

from .helpers import FakeClient, default_status


@pytest.hookimpl(trylast=True)
def pytest_runtest_setup(item):
    """Re-enable sockets for ``live`` tests so they reach a real device.

    pytest-homeassistant-custom-component disables sockets before every test;
    this hook runs after (``trylast=True``) and undoes it for live tests only.
    """
    if item.get_closest_marker("live") is not None:
        import socket

        import pytest_socket

        pytest_socket.enable_socket()
        socket.socket.connect = pytest_socket._true_connect


@pytest.fixture(scope="session", autouse=True)
def _prewarm_aiohttp_shutdown_thread():
    """Pre-create + close an aiohttp session once so the per-test thread diff is empty."""
    import asyncio

    import aiohttp

    async def _poke():
        session = aiohttp.ClientSession()
        await session.close()

    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(_poke())
    finally:
        loop.close()
    yield


@pytest.fixture
def fake_client() -> FakeClient:
    return FakeClient()


@pytest.fixture
def setup_integration(hass, enable_custom_integrations, monkeypatch):
    """Set up the integration backed by a FakeClient; returns (entry, client)."""

    async def _setup(status=None):
        client = FakeClient(status if status is not None else default_status())
        monkeypatch.setattr(
            "custom_components.da11arc.Da11arcClient",
            lambda *a, **k: client,
        )
        entry = MockConfigEntry(
            domain=DOMAIN,
            data={CONF_HOST: "10.0.0.5", CONF_PORT: 8000},
            unique_id="de:ad:be:ef:00:01",
            title="DA11ARC",
        )
        entry.add_to_hass(hass)
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        return entry, client

    return _setup
