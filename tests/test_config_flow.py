from __future__ import annotations

from dataclasses import replace

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.da11arc.const import DOMAIN

# Import the exception from the integration's module path (not the top-level
# ``pyda11arc``): the config flow catches that class, and the two import paths
# are distinct module objects with distinct class identities.
from custom_components.da11arc.pyda11arc import Da11arcConnectionError

from .helpers import FakeClient, default_status


@pytest.fixture(autouse=True)
def _enable(enable_custom_integrations):
    """Make the custom integration discoverable for all flows in this module."""
    yield


def _patch_client(monkeypatch, client):
    monkeypatch.setattr(
        "custom_components.da11arc.config_flow.Da11arcClient",
        lambda *a, **k: client,
    )


async def test_user_flow_success(hass, monkeypatch):
    _patch_client(monkeypatch, FakeClient())
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "10.0.0.5", CONF_PORT: 8000}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "DA11ARC-LivingRoom"
    assert result["data"] == {CONF_HOST: "10.0.0.5", CONF_PORT: 8000}
    assert result["result"].unique_id == "de:ad:be:ef:00:01"


async def test_user_flow_cannot_connect(hass, monkeypatch):
    client = FakeClient()
    client.fail = Da11arcConnectionError("nope")
    _patch_client(monkeypatch, client)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "10.0.0.5", CONF_PORT: 8000}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_flow_duplicate_aborts(hass, monkeypatch):
    MockConfigEntry(
        domain=DOMAIN,
        unique_id="de:ad:be:ef:00:01",
        data={CONF_HOST: "10.0.0.9", CONF_PORT: 8000},
    ).add_to_hass(hass)
    _patch_client(monkeypatch, FakeClient())
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "10.0.0.5", CONF_PORT: 8000}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure_wrong_device_aborts(hass, monkeypatch):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="de:ad:be:ef:00:01",
        data={CONF_HOST: "10.0.0.5", CONF_PORT: 8000},
    )
    entry.add_to_hass(hass)

    other = FakeClient(replace(default_status(), mac="aa:bb:cc:dd:ee:ff"))
    _patch_client(monkeypatch, other)

    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "10.0.0.6", CONF_PORT: 8000}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_device"
