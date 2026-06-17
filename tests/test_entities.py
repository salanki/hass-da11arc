from __future__ import annotations

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.da11arc.const import DOMAIN
from custom_components.da11arc.pyda11arc import Da11arcConnectionError

MAC = "de:ad:be:ef:00:01"


def _entity_id(hass, platform: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{MAC}_{key}")
    assert entity_id is not None, f"{platform}/{key} not registered"
    return entity_id


async def test_entities_created_with_state(setup_integration, hass):
    await setup_integration()
    assert hass.states.get(_entity_id(hass, "number", "volume")).state == "70"
    assert hass.states.get(_entity_id(hass, "switch", "mute")).state == "off"
    assert hass.states.get(_entity_id(hass, "sensor", "temperature")).state == "46.0"
    uptime = hass.states.get(_entity_id(hass, "sensor", "uptime"))
    assert uptime.state not in (None, "", STATE_UNAVAILABLE, "unknown")


async def test_device_registered_with_mac(setup_integration, hass):
    await setup_integration()
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, MAC)})
    assert device is not None
    assert device.manufacturer == "Blustream"
    assert device.model == "DA11ARC"
    assert (dr.CONNECTION_NETWORK_MAC, MAC) in device.connections


async def test_set_volume(setup_integration, hass):
    _, client = await setup_integration()
    eid = _entity_id(hass, "number", "volume")
    await hass.services.async_call(
        "number", "set_value", {"entity_id": eid, "value": 33}, blocking=True
    )
    assert client.volume_sets == [33]
    assert hass.states.get(eid).state == "33"  # optimistic


async def test_mute_toggle(setup_integration, hass):
    _, client = await setup_integration()
    eid = _entity_id(hass, "switch", "mute")
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": eid}, blocking=True
    )
    assert client.mute_sets == [True]
    assert hass.states.get(eid).state == "on"
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": eid}, blocking=True
    )
    assert client.mute_sets == [True, False]
    assert hass.states.get(eid).state == "off"


async def test_availability_flips_on_update_failure(setup_integration, hass):
    entry, client = await setup_integration()
    eid = _entity_id(hass, "number", "volume")
    assert hass.states.get(eid).state == "70"

    client.fail = Da11arcConnectionError("device gone")
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(eid).state == STATE_UNAVAILABLE


async def test_unload_closes_client(setup_integration, hass):
    entry, client = await setup_integration()
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert client.closed is True
