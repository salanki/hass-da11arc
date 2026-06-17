from __future__ import annotations

import pytest

from pyda11arc import Da11arcParseError, parse_status

from .helpers import STATUS_TABLE


def test_parses_reference_dump():
    status = parse_status(STATUS_TABLE)
    assert status.volume == 70
    assert status.mute is False
    assert status.mac == "DE:AD:BE:EF:00:01"
    assert status.name == "DA11ARC-LivingRoom"
    assert status.firmware == "V1.3.0"
    assert status.ip == "192.168.1.50"  # zero-pad stripped
    assert status.cec is True
    assert status.temperature_c == 46.0
    assert status.uptime_seconds == 22 * 86400 + 24 * 60 + 51


def test_muted_and_zero_volume():
    table = STATUS_TABLE.replace(
        "01       HDMI    70        Off     3",
        "01       HDMI    0         On      3",
    )
    status = parse_status(table)
    assert status.volume == 0
    assert status.mute is True


def test_local_name_with_spaces_is_preserved():
    table = STATUS_TABLE.replace(
        "DA11ARC-LivingRoom",
        "Living Room",
    )
    status = parse_status(table)
    assert status.name == "Living Room"
    assert status.mac == "DE:AD:BE:EF:00:01"


def test_lowercase_hyphen_mac_kept_verbatim():
    table = STATUS_TABLE.replace("DE:AD:BE:EF:00:01", "de-ad-be-ef-00-01")
    status = parse_status(table)
    assert status.mac == "de-ad-be-ef-00-01"


def test_crlf_and_cr_only_line_endings():
    assert parse_status(STATUS_TABLE.replace("\n", "\r\n")).volume == 70
    assert parse_status(STATUS_TABLE.replace("\n", "\r")).volume == 70


def test_echo_and_prompt_noise_is_ignored():
    noisy = f"STATUS\r\n{STATUS_TABLE}\r\nDA11ARC>"
    assert parse_status(noisy).volume == 70


def test_missing_temperature_is_none_not_fatal():
    table = STATUS_TABLE.replace(
        "0022:00:24:51               46C",
        "0022:00:24:51",
    )
    status = parse_status(table)
    assert status.temperature_c is None
    assert status.uptime_seconds is not None


def test_malformed_uptime_is_none():
    table = STATUS_TABLE.replace(
        "0022:00:24:51               46C",
        "garbage                     46C",
    )
    assert parse_status(table).uptime_seconds is None


def test_missing_mac_is_fatal():
    table = STATUS_TABLE.replace(
        "23        DE:AD:BE:EF:00:01  DA11ARC-LivingRoom", ""
    )
    with pytest.raises(Da11arcParseError):
        parse_status(table)


def test_missing_volume_is_fatal():
    table = STATUS_TABLE.replace(
        "01       HDMI    70        Off     3", ""
    )
    with pytest.raises(Da11arcParseError):
        parse_status(table)


def test_nonnumeric_volume_is_fatal():
    table = STATUS_TABLE.replace(
        "01       HDMI    70        Off     3",
        "01       HDMI    --        Off     3",
    )
    with pytest.raises(Da11arcParseError):
        parse_status(table)


def test_out_of_range_volume_is_fatal():
    table = STATUS_TABLE.replace(
        "01       HDMI    70        Off     3",
        "01       HDMI    250       Off     3",
    )
    with pytest.raises(Da11arcParseError):
        parse_status(table)


def test_malformed_mac_is_fatal():
    table = STATUS_TABLE.replace("DE:AD:BE:EF:00:01", "not-a-mac-address!")
    with pytest.raises(Da11arcParseError):
        parse_status(table)


def test_firmware_falls_back_when_no_mcu_main():
    table = STATUS_TABLE.replace(
        "      FW Version:MCU_Main V1.3.0/MCU_Sub V2.0.0/DEP_SDK V1.3.3.5_20240821",
        "      FW Version:something else",
    )
    assert parse_status(table).firmware == "something else"
