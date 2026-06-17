"""Exceptions for the Blustream DA11ARC client."""

from __future__ import annotations


class Da11arcError(Exception):
    """Base error for all DA11ARC client failures."""


class Da11arcConnectionError(Da11arcError):
    """Raised when the TCP connection cannot be established or is lost."""


class Da11arcCommandError(Da11arcError):
    """Raised when the device rejects a command.

    The device replies with ``[ERROR]<message>`` on failure; ``message`` holds
    the text after the marker.
    """


class Da11arcParseError(Da11arcError):
    """Raised when a STATUS response is missing mandatory fields.

    Identity (MAC) and core state (volume, mute) are required; a response that
    lacks them is treated as a protocol failure rather than silently producing
    a half-populated status.
    """
