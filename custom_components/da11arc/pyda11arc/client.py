"""Async client for the Blustream DA11ARC terminal control protocol.

The DA11ARC exposes a line-based *terminal* (not a structured GET/SET API) on
two ports: ``23`` (Telnet, emits IAC negotiation) and ``8000`` (raw TCP, the
"TCP/IP Port"). Default to ``8000`` — it is clean. ``23`` is still usable: the
client strips Telnet IAC sequences defensively.

Wire behaviour (verified against FW V1.3.0)
-------------------------------------------
* The raw port (8000) sends **nothing** on connect; the Telnet port (23) sends a
  banner ending in ``DA11ARC>`` plus IAC negotiation. To work on both without
  blocking, the client does not drain a connect banner — it synchronises each
  command on the command's own echo (which the banner never contains).
* Each command is echoed, then its response prints, then the ``DA11ARC>`` prompt.
  Responses are multi-line and variable length, so reads run until the
  ``DA11ARC>`` sentinel rather than counting lines.
* ``STATUS`` prints the full status table; ``IN 1 VOL n`` / ``IN 1 MUTE ON|OFF``
  reply ``[SUCCESS]...`` or ``[ERROR]...``.

A single persistent socket carries all commands, serialised through a lock.
On any I/O fault the socket is dropped and the (idempotent) command is retried
once on a fresh connection.
"""

from __future__ import annotations

import asyncio
import logging

from .exceptions import (
    Da11arcCommandError,
    Da11arcConnectionError,
)
from .models import Da11arcStatus
from .parser import parse_status

_LOGGER = logging.getLogger(__name__)

DEFAULT_PORT = 8000
DEFAULT_TIMEOUT = 6.0
ARC_INPUT = 1

_PROMPT = b"DA11ARC>"
_MAX_RESPONSE = 65536

# Telnet
_IAC = 0xFF
_SB = 0xFA
_SE = 0xF0
_NEGOTIATIONS = (0xFB, 0xFC, 0xFD, 0xFE)  # WILL / WONT / DO / DONT


def _strip_iac(data: bytes) -> bytes:
    """Remove Telnet IAC sequences from a fully-assembled response.

    Handles 2-byte commands, 3-byte option negotiations, ``SB ... SE``
    subnegotiation, and escaped ``IAC IAC`` -> literal ``0xFF``. Operating on the
    assembled response (read up to the prompt) means a sequence is never split
    across a read boundary here.
    """
    if _IAC not in data:
        return data
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        byte = data[i]
        if byte != _IAC:
            out.append(byte)
            i += 1
            continue
        if i + 1 >= n:
            break  # dangling IAC
        cmd = data[i + 1]
        if cmd == _IAC:
            out.append(_IAC)
            i += 2
        elif cmd == _SB:
            j = i + 2
            while j + 1 < n and not (data[j] == _IAC and data[j + 1] == _SE):
                j += 1
            i = j + 2
        elif cmd in _NEGOTIATIONS:
            i += 3
        else:
            i += 2
    return bytes(out)


class Da11arcClient:
    """Persistent async client for a single DA11ARC."""

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_PORT,
        *,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self._host = host
        self._port = port
        self._timeout = timeout

        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._buffer = b""
        self._lock = asyncio.Lock()
        self._closed = False

    @property
    def host(self) -> str:
        return self._host

    # -- connection management ------------------------------------------

    async def _ensure_connection(self) -> None:
        if self._writer is not None and not self._writer.is_closing():
            return
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self._host, self._port),
                timeout=self._timeout,
            )
        except (OSError, asyncio.TimeoutError) as err:
            self._reader = self._writer = None
            raise Da11arcConnectionError(
                f"cannot connect to {self._host}:{self._port}: {err}"
            ) from err
        self._buffer = b""
        # No banner drain here: the raw TCP port (8000) sends nothing on connect
        # and would hang a prompt-read. Each command instead synchronises on its
        # own echo (see _command), which also skips the Telnet (23) connect
        # banner since the banner never contains the echoed command.

    async def _drop_connection(self) -> None:
        writer, self._writer, self._reader = self._writer, None, None
        self._buffer = b""
        if writer is None:
            return
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:  # noqa: BLE001 - best-effort teardown
            pass

    async def _fill(self) -> None:
        """Read one chunk into the buffer; raise on EOF, timeout, or overflow."""
        assert self._reader is not None
        try:
            chunk = await asyncio.wait_for(
                self._reader.read(4096), timeout=self._timeout
            )
        except asyncio.TimeoutError as err:
            raise Da11arcConnectionError("timed out waiting for response") from err
        if not chunk:
            raise Da11arcConnectionError("connection closed by peer")
        self._buffer += chunk
        if len(self._buffer) > _MAX_RESPONSE:
            raise Da11arcConnectionError("response exceeded maximum size")

    async def _read_until(self, needle: bytes, start: int = 0) -> int:
        """Read until ``needle`` appears at or after ``start``; return its index."""
        while True:
            index = self._buffer.find(needle, start)
            if index != -1:
                return index
            await self._fill()

    # -- command exchange -----------------------------------------------

    def _decode(self, raw: bytes) -> str:
        """IAC-strip, decode, and raise on a device ``[ERROR]`` marker."""
        text = _strip_iac(raw).decode("utf-8", errors="replace")
        cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
        for line in cleaned.split("\n"):
            if "[ERROR]" in line:
                raise Da11arcCommandError(line.split("[ERROR]", 1)[1].strip())
        return cleaned

    async def _command(self, command: str) -> str:
        """Send a command and return its decoded response text.

        Serialised through the lock. The device echoes the command, then prints
        the response, then the ``DA11ARC>`` prompt. We sync on the echo first
        (skipping any connect banner), then read the body up to the prompt.

        Retries once on connection failure (reads and the idempotent volume/mute
        writes are safe to repeat). A :class:`Da11arcCommandError` (device
        ``[ERROR]``) is not retried.
        """
        echo = command.encode()
        async with self._lock:
            if self._closed:
                raise Da11arcConnectionError("client is closed")
            last: Exception | None = None
            for _ in range(2):
                try:
                    await self._ensure_connection()
                    assert self._writer is not None
                    self._writer.write(echo + b"\r\n")
                    await asyncio.wait_for(
                        self._writer.drain(), timeout=self._timeout
                    )
                    # Skip up to and including the echoed command line.
                    echo_index = await self._read_until(echo)
                    nl_index = await self._read_until(b"\n", echo_index)
                    self._buffer = self._buffer[nl_index + 1 :]
                    # Read the response body up to the prompt.
                    prompt_index = await self._read_until(_PROMPT)
                    body = self._buffer[:prompt_index]
                    self._buffer = self._buffer[prompt_index + len(_PROMPT) :]
                    return self._decode(body)
                except asyncio.CancelledError:
                    # Cancelled mid-exchange leaves unconsumed echo/body/prompt on
                    # the wire; drop the socket so the next command can't misread
                    # stale bytes (repeated STATUS echoes are identical).
                    await self._drop_connection()
                    raise
                except (OSError, asyncio.TimeoutError, Da11arcConnectionError) as err:
                    last = err
                    await self._drop_connection()
            raise Da11arcConnectionError(f"command {command!r} failed: {last}")

    # -- public API ------------------------------------------------------

    async def async_get_status(self) -> Da11arcStatus:
        return parse_status(await self._command("STATUS"))

    async def async_set_volume(self, volume: int) -> None:
        if not 0 <= volume <= 100:
            raise ValueError(f"volume {volume} out of range 0..100")
        await self._command(f"IN {ARC_INPUT} VOL {volume}")

    async def async_set_mute(self, mute: bool) -> None:
        await self._command(f"IN {ARC_INPUT} MUTE {'ON' if mute else 'OFF'}")

    async def async_close(self) -> None:
        """Mark closed and tear down the socket without racing an in-flight command."""
        self._closed = True
        async with self._lock:
            await self._drop_connection()
