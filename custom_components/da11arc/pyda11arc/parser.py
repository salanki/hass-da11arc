"""Pure parser for the DA11ARC ``STATUS`` table.

Kept free of any I/O so it can be unit-tested against canned dumps. The device
prints fixed-width sections; each is located by its header line and read from
the next non-blank line. Columns are split header-count-aware
(``str.split(None, n)``) so the final free-text column (the device ``Local``
name) may contain spaces without shifting earlier fields.

Reference dump (FW V1.3.0)::

    Uptime(Day:Hour:Min:Sec)    Temperature
    0022:00:24:51               46C

    Input    Name    Volume    Mute    Vol_Step
    01       HDMI    70        Off     3

    CEC      CEC_Step
    On       3

    DHCP      IP               Subnet Mask      Gateway          TCP/IP Port
    On        192.168.001.050  255.255.255.000  192.168.001.001  8000

    Telnet    Mac                Local
    23        DE:AD:BE:EF:00:01  DA11ARC-LivingRoom
"""

from __future__ import annotations

import re

from .exceptions import Da11arcParseError
from .models import Da11arcStatus

# DE:AD:BE:EF:00:01 or de-ad-be-ef-00-01
_MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}([:-][0-9A-Fa-f]{2}){5}$")


def _normalize_lines(text: str) -> list[str]:
    """Split on any line ending (CRLF / CR / LF) and right-strip each line."""
    unified = text.replace("\r\n", "\n").replace("\r", "\n")
    return [line.rstrip() for line in unified.split("\n")]


def _columns(header: str, row: str) -> dict[str, str]:
    """Map header tokens to row values, header-count-aware.

    The last column keeps any internal whitespace, so a ``Local`` name with
    spaces stays intact.
    """
    headers = header.split()
    if not headers:
        return {}
    parts = row.split(None, len(headers) - 1)
    return {h: parts[i].strip() for i, h in enumerate(headers) if i < len(parts)}


def _next_data(lines: list[str], index: int) -> str | None:
    """Return the first non-blank line after ``index``."""
    for line in lines[index + 1 :]:
        if line.strip():
            return line
    return None


def _to_int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(value.strip())
    except (TypeError, ValueError):
        return None


def _to_on_off(value: str | None) -> bool | None:
    if value is None:
        return None
    v = value.strip().upper()
    if v in ("ON", "1", "TRUE", "YES"):
        return True
    if v in ("OFF", "0", "FALSE", "NO"):
        return False
    return None


def _to_temperature(value: str | None) -> float | None:
    """``"46C"`` -> ``46.0``; tolerant of a trailing unit and sign."""
    if value is None:
        return None
    cleaned = "".join(c for c in value if c.isdigit() or c in ".-")
    try:
        return float(cleaned)
    except (TypeError, ValueError):
        return None


def _uptime_seconds(value: str | None) -> int | None:
    """``"0022:00:24:51"`` (DD:HH:MM:SS) -> total seconds."""
    if value is None:
        return None
    parts = value.strip().split(":")
    if len(parts) != 4:
        return None
    try:
        days, hours, minutes, seconds = (int(p) for p in parts)
    except (TypeError, ValueError):
        return None
    return ((days * 24 + hours) * 60 + minutes) * 60 + seconds


def _normalize_ip(value: str | None) -> str | None:
    """``"192.168.001.050"`` -> ``"192.168.1.50"`` (strip octet zero-pad)."""
    if value is None:
        return None
    octets = value.strip().split(".")
    if len(octets) != 4:
        return value.strip() or None
    try:
        return ".".join(str(int(o)) for o in octets)
    except (TypeError, ValueError):
        return value.strip()


def _firmware(line: str) -> str | None:
    """Pull the MCU_Main version out of the ``FW Version:`` line.

    ``FW Version:MCU_Main V1.3.0/MCU_Sub V2.0.0/DEP_SDK ...`` -> ``V1.3.0``;
    falls back to the whole string after the colon if the shape is unexpected.
    """
    after = line.split("FW Version:", 1)[1].strip()
    for segment in after.split("/"):
        tokens = segment.split()
        if len(tokens) >= 2 and tokens[0].upper() == "MCU_MAIN":
            return tokens[1]
    return after or None


def parse_status(text: str) -> Da11arcStatus:
    """Parse a raw ``STATUS`` response into a :class:`Da11arcStatus`.

    Raises :class:`Da11arcParseError` if MAC, volume, or mute are missing — the
    device identity and core state are mandatory.
    """
    lines = _normalize_lines(text)

    volume = mute = uptime = temperature = None
    mac = name = firmware = ip = cec = None

    for i, raw in enumerate(lines):
        line = raw.strip()
        if not line:
            continue
        if "FW Version:" in line:
            firmware = _firmware(line)
        elif line.startswith("Uptime"):
            data = _next_data(lines, i)
            if data is not None:
                cols = _columns(line, data)
                values = list(cols.values())
                uptime = values[0] if values else None
                temperature = values[1] if len(values) > 1 else None
        elif "Volume" in line and "Mute" in line:
            data = _next_data(lines, i)
            if data is not None:
                cols = _columns(line, data)
                volume = cols.get("Volume")
                mute = cols.get("Mute")
        elif line.startswith("CEC") and "CEC_Step" in line:
            data = _next_data(lines, i)
            if data is not None:
                cec = _columns(line, data).get("CEC")
        elif "Mac" in line and "Local" in line:
            data = _next_data(lines, i)
            if data is not None:
                cols = _columns(line, data)
                mac = cols.get("Mac")
                name = cols.get("Local")
        elif "IP" in line and ("DHCP" in line or "Subnet" in line):
            data = _next_data(lines, i)
            if data is not None:
                ip = _columns(line, data).get("IP")

    mac_value = mac.strip() if mac else None
    if not mac_value or not _MAC_RE.match(mac_value):
        raise Da11arcParseError(f"STATUS response had no valid MAC address ({mac!r})")

    volume_value = _to_int(volume)
    if volume_value is None or not 0 <= volume_value <= 100:
        raise Da11arcParseError(f"STATUS response had no valid volume ({volume!r})")

    mute_value = _to_on_off(mute)
    if mute_value is None:
        raise Da11arcParseError(f"STATUS response had no parseable mute ({mute!r})")

    return Da11arcStatus(
        volume=volume_value,
        mute=mute_value,
        mac=mac_value,
        name=name.strip() if name else mac_value,
        firmware=firmware,
        ip=_normalize_ip(ip),
        cec=_to_on_off(cec),
        temperature_c=_to_temperature(temperature),
        uptime_seconds=_uptime_seconds(uptime),
    )
