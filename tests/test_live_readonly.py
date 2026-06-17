"""Opt-in, read-only tests against a real DA11ARC.

Run with ``make test-live`` (sets host networking) after exporting
``DA11ARC_HOST`` (and optionally ``DA11ARC_PORT``). These never write to the
device — they only read STATUS.
"""

from __future__ import annotations

import os

import pytest

from pyda11arc import Da11arcClient

HOST = os.environ.get("DA11ARC_HOST")
PORT = int(os.environ.get("DA11ARC_PORT", "8000"))

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not HOST, reason="DA11ARC_HOST not set"),
]


async def test_live_status():
    client = Da11arcClient(HOST, PORT)
    try:
        status = await client.async_get_status()
    finally:
        await client.async_close()
    assert status.mac
    assert 0 <= status.volume <= 100
    assert isinstance(status.mute, bool)
    assert status.uptime_seconds is not None and status.uptime_seconds >= 0
