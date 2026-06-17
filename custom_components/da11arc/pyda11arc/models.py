"""Data models for the Blustream DA11ARC client.

Plain dataclasses — the control protocol is a line-based terminal that prints a
fixed-width ``STATUS`` table, so there is no JSON layer to validate.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Da11arcInfo:
    """Static device identity, read once at setup."""

    mac: str
    name: str
    firmware: str | None = None
    ip: str | None = None
    model: str = "DA11ARC"
    manufacturer: str = "Blustream"


@dataclass(frozen=True)
class Da11arcStatus:
    """Parsed ``STATUS`` snapshot.

    Carries both the dynamic state polled each cycle (volume, mute, uptime,
    temperature) and the static identity fields (mac, name, firmware, ip) so a
    single ``STATUS`` round-trip serves discovery and the first refresh.
    """

    volume: int
    mute: bool
    mac: str
    name: str
    firmware: str | None = None
    ip: str | None = None
    cec: bool | None = None
    temperature_c: float | None = None
    # Kept in equality (not excluded): the boot-time sensor derives ``now -
    # uptime`` each poll, so the coordinator must keep refreshing it or the
    # computed boot time would drift. Recorder spam from that derivation is
    # suppressed by a tolerance guard in the sensor, not here.
    uptime_seconds: int | None = None
