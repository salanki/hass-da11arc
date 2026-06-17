"""Shared test data and an in-memory fake DA11ARC client."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from pyda11arc import Da11arcStatus

# A realistic STATUS table as the device prints it (FW V1.3.0). Lines use ``\n``
# here; the parser normalizes any line ending, and the client tests add ``\r\n``.
STATUS_TABLE = """\
=================================================================
      DA11ARC Status
      FW Version:MCU_Main V1.3.0/MCU_Sub V2.0.0/DEP_SDK V1.3.3.5_20240821

Uptime(Day:Hour:Min:Sec)    Temperature
0022:00:24:51               46C

Input    Name    Volume    Mute    Vol_Step
01       HDMI    70        Off     3

CEC      CEC_Step
On       3

DHCP      IP               Subnet Mask      Gateway          TCP/IP Port
On        192.168.001.050  255.255.255.000  192.168.001.001  8000
(Static)  192.168.000.200  255.255.255.000  192.168.000.001  8000

Telnet    Mac                Local
23        DE:AD:BE:EF:00:01  DA11ARC-LivingRoom
=================================================================
"""

BANNER = (
    "\r\n"
    "================================= \r\n"
    "DA11ARC Terminal Control System\r\n"
    "FW Version : V1.3.0\r\n"
    'Type "HELP" For More Information\r\n'
    "================================= \r\n"
    "\r\n"
    "DA11ARC>"
)


def default_status() -> Da11arcStatus:
    return Da11arcStatus(
        volume=70,
        mute=False,
        mac="DE:AD:BE:EF:00:01",
        name="DA11ARC-LivingRoom",
        firmware="V1.3.0",
        ip="192.168.1.50",
        cec=True,
        temperature_c=46.0,
        uptime_seconds=22 * 86400 + 24 * 60 + 51,
    )


class FakeClient:
    """In-memory DA11ARC: serves a status snapshot, records writes."""

    def __init__(self, status: Da11arcStatus | None = None, **_: Any) -> None:
        self._status = status if status is not None else default_status()
        self.volume_sets: list[int] = []
        self.mute_sets: list[bool] = []
        self.closed = False
        self.fail: Exception | None = None

    @property
    def host(self) -> str:
        return "fake"

    async def async_get_status(self) -> Da11arcStatus:
        if self.fail is not None:
            raise self.fail
        return self._status

    async def async_set_volume(self, volume: int) -> None:
        if not 0 <= volume <= 100:
            raise ValueError(f"volume {volume} out of range 0..100")
        self.volume_sets.append(volume)
        self._status = replace(self._status, volume=volume)

    async def async_set_mute(self, mute: bool) -> None:
        self.mute_sets.append(mute)
        self._status = replace(self._status, mute=mute)

    async def async_close(self) -> None:
        self.closed = True
