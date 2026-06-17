"""Socket-level tests for the DA11ARC client against a real asyncio server."""

from __future__ import annotations

import asyncio

import pytest

from pyda11arc import (
    Da11arcClient,
    Da11arcCommandError,
    Da11arcConnectionError,
    _strip_iac,
)

from .helpers import BANNER, STATUS_TABLE

pytestmark = pytest.mark.usefixtures("socket_enabled")


class FakeServer:
    """A scriptable DA11ARC over a real loopback socket.

    ``handler(command) -> str | bytes`` returns the body for each received
    command (bytes let a test inject raw Telnet IAC). The server sends the
    banner on connect, then for each ``\\r\\n``-terminated command writes the
    echo, the handler body, and the prompt.
    """

    def __init__(
        self,
        handler,
        *,
        chunk: int | None = None,
        banner: bool = True,
        hang: bool = False,
    ):
        self._handler = handler
        self._chunk = chunk
        self._banner = banner
        self._hang = hang
        self._server: asyncio.AbstractServer | None = None
        self.port = 0
        self.connections = 0
        self.received: list[str] = []

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._on_client, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]

    async def _write(self, writer: asyncio.StreamWriter, data: bytes) -> None:
        if self._chunk:
            for i in range(0, len(data), self._chunk):
                writer.write(data[i : i + self._chunk])
                await writer.drain()
                await asyncio.sleep(0)
        else:
            writer.write(data)
            await writer.drain()

    async def _on_client(self, reader, writer):
        self.connections += 1
        if self._banner:
            await self._write(writer, BANNER.encode())
        try:
            while True:
                raw = await reader.readline()
                if not raw:
                    break
                command = raw.decode().strip()
                self.received.append(command)
                if self._hang:
                    await reader.read()  # never respond; unblock when client closes
                    return
                body = self._handler(command)
                if isinstance(body, str):
                    body = body.encode()
                await self._write(writer, command.encode() + b"\r\n" + body + b"\r\nDA11ARC>")
        except (ConnectionResetError, BrokenPipeError):
            pass
        finally:
            try:
                writer.close()
            except Exception:  # noqa: BLE001
                pass

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()


def _status_handler(command: str) -> str:
    if command == "STATUS":
        return STATUS_TABLE.rstrip("\n")
    if command.startswith("IN ") and "VOL" in command:
        value = command.rsplit(" ", 1)[1]
        return f"[SUCCESS]Set input volume to {value}."
    if command.startswith("IN ") and "MUTE" in command:
        return "[SUCCESS]Set input mute."
    return "[ERROR]Command not found."


@pytest.fixture
async def server():
    srv = FakeServer(_status_handler)
    await srv.start()
    yield srv
    await srv.stop()


async def test_get_status_over_socket(server):
    client = Da11arcClient("127.0.0.1", server.port)
    status = await client.async_get_status()
    assert status.volume == 70
    assert status.mac == "DE:AD:BE:EF:00:01"
    await client.async_close()


async def test_sequential_commands_reuse_one_connection(server):
    client = Da11arcClient("127.0.0.1", server.port)
    await client.async_get_status()
    await client.async_set_volume(55)
    await client.async_set_mute(True)
    assert server.connections == 1
    assert server.received == ["STATUS", "IN 1 VOL 55", "IN 1 MUTE ON"]
    await client.async_close()


async def test_raw_port_sends_no_connect_banner():
    # Port 8000 (raw TCP) sends nothing on connect — only echo+response+prompt
    # after a command. The client must not block waiting for a connect banner.
    srv = FakeServer(_status_handler, banner=False)
    await srv.start()
    try:
        client = Da11arcClient("127.0.0.1", srv.port)
        status = await client.async_get_status()
        assert status.volume == 70
        await client.async_set_volume(40)
        assert srv.connections == 1
        await client.async_close()
    finally:
        await srv.stop()


async def test_prompt_split_across_chunks():
    srv = FakeServer(_status_handler, chunk=7)
    await srv.start()
    try:
        client = Da11arcClient("127.0.0.1", srv.port)
        status = await client.async_get_status()
        assert status.volume == 70
        await client.async_close()
    finally:
        await srv.stop()


async def test_device_error_raises_command_error(server):
    client = Da11arcClient("127.0.0.1", server.port)
    with pytest.raises(Da11arcCommandError):
        await client._command("FOOBAR")
    await client.async_close()


async def test_volume_out_of_range_raises_value_error(server):
    client = Da11arcClient("127.0.0.1", server.port)
    with pytest.raises(ValueError):
        await client.async_set_volume(200)
    await client.async_close()


async def test_reconnects_after_dropped_connection():
    # Server drops the socket after the banner (serves 0 commands), forcing the
    # client's single retry onto a fresh connection that then succeeds.
    state = {"first": True}

    def handler(command):
        return STATUS_TABLE.rstrip("\n")

    class FlakyServer(FakeServer):
        async def _on_client(self, reader, writer):
            if state["first"]:
                state["first"] = False
                self.connections += 1
                await self._write(writer, BANNER.encode())
                writer.close()
                await writer.wait_closed()
                return
            await super()._on_client(reader, writer)

    srv = FlakyServer(handler)
    await srv.start()
    try:
        client = Da11arcClient("127.0.0.1", srv.port)
        status = await client.async_get_status()
        assert status.volume == 70
        assert srv.connections == 2
        await client.async_close()
    finally:
        await srv.stop()


async def test_cancelled_command_drops_connection():
    # A command cancelled mid-exchange must drop the socket so stale bytes can't
    # desync the next command.
    srv = FakeServer(_status_handler, banner=False, hang=True)
    await srv.start()
    try:
        client = Da11arcClient("127.0.0.1", srv.port)
        task = asyncio.create_task(client.async_get_status())
        await asyncio.sleep(0.1)  # let it connect + write + block on the read
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert client._writer is None  # connection was dropped
        await client.async_close()
    finally:
        await srv.stop()


async def test_connection_refused_raises_connection_error():
    client = Da11arcClient("127.0.0.1", 1)  # nothing listening
    with pytest.raises(Da11arcConnectionError):
        await client.async_get_status()
    await client.async_close()


async def test_concurrent_commands_are_serialized(server):
    client = Da11arcClient("127.0.0.1", server.port)
    results = await asyncio.gather(
        client.async_get_status(),
        client.async_get_status(),
        client.async_get_status(),
    )
    assert all(r.volume == 70 for r in results)
    assert server.connections == 1
    await client.async_close()


def test_strip_iac_negotiation_and_subnegotiation():
    # IAC DO ECHO (3 bytes) + literal "OK" + IAC SB ... IAC SE + escaped IAC IAC
    raw = (
        b"\xff\xfd\x01"
        b"OK"
        b"\xff\xfa\x18ansi\xff\xf0"
        b"\xff\xff!"
    )
    assert _strip_iac(raw) == b"OK\xff!"


def test_strip_iac_noop_when_absent():
    assert _strip_iac(b"plain text") == b"plain text"


async def test_telnet_iac_in_stream_is_stripped():
    def handler(command):
        # prepend raw IAC DO ECHO bytes as a telnet port would
        return b"\xff\xfd\x01" + STATUS_TABLE.rstrip("\n").encode()

    srv = FakeServer(handler)
    await srv.start()
    try:
        client = Da11arcClient("127.0.0.1", srv.port)
        status = await client.async_get_status()
        assert status.volume == 70
        await client.async_close()
    finally:
        await srv.stop()
