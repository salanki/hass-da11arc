# Blustream DA11ARC — Home Assistant integration

A custom [Home Assistant](https://www.home-assistant.io/) integration for the
**Blustream DA11ARC** 2-channel HDMI-ARC → Dante audio encoder. It controls the
device over its local TCP terminal protocol — no cloud, local polling only.

## Entities

Each configured DA11ARC exposes:

| Entity | Type | Description |
|---|---|---|
| Volume | `number` (slider 0–100) | ARC input volume (`0` = mute level, `100` = 0 dB) |
| Mute | `switch` | Mute / unmute the ARC input |
| Temperature | `sensor` (diagnostic) | Device temperature in °C |
| Uptime | `sensor` (diagnostic) | Device boot time, derived from reported uptime |

Device reachability is reflected by standard Home Assistant entity availability
(entities go *unavailable* when the device can't be polled).

## Installation (HACS)

1. In HACS → **Integrations** → ⋮ → **Custom repositories**, add
   `https://github.com/salanki/hass-da11arc` with category **Integration**.
2. Install **Blustream DA11ARC** and restart Home Assistant.
3. **Settings → Devices & Services → Add Integration → Blustream DA11ARC**.

## Configuration

Enter the device IP (or hostname) and control port.

- **Port 8000** (default, recommended) is the raw TCP control port — clean, no
  Telnet negotiation.
- **Port 23** (Telnet) also works; the client strips Telnet IAC sequences.

You can find the device IP in Audinate's Dante Controller (device info), or on
the DA11ARC web UI. Each device is identified by its MAC address, so you can add
several DA11ARCs.

## How it works

The DA11ARC has no structured API — it presents an interactive terminal that
prints a fixed-width `STATUS` table and accepts `IN 1 VOL n` / `IN 1 MUTE ON|OFF`
commands. The integration keeps one persistent, lock-serialised socket per
device, polls `STATUS` on an interval, and parses volume, mute, temperature, and
uptime from it. Writes are applied optimistically so the slider and switch don't
snap back while the next poll lands.

## Development

```bash
make check        # ruff + pytest in Docker (the CI gate)
make test         # full pytest suite
make test-live    # opt-in, read-only, hits a real device (needs DA11ARC_HOST)
```

The device client lives in `custom_components/da11arc/pyda11arc/` and is pure
Python with no Home Assistant dependency, so it is unit-tested in isolation
(`parse_status` and the socket protocol especially).

## License

MIT — see [LICENSE](LICENSE).
