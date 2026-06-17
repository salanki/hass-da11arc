"""Constants for the Blustream DA11ARC integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "da11arc"

DEFAULT_PORT = 8000
DEFAULT_SCAN_INTERVAL = timedelta(seconds=15)

VOLUME_MIN = 0
VOLUME_MAX = 100
VOLUME_STEP = 1

# The boot-time sensor recomputes ``now - uptime`` each poll; only report a new
# value when it shifts more than this, to avoid recorder churn from jitter.
UPTIME_TOLERANCE = timedelta(seconds=30)
