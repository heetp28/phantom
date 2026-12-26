"""UDP LAN discovery responder so the Android app can find this PC automatically."""

from __future__ import annotations

import asyncio
import logging
import socket

from .protocol import (
    MAX_UDP_BYTES,
    PROTOCOL_VERSION,
    ProtocolError,
    decode_json_object,
    encode_message,
)

logger = logging.getLogger(__name__)


class DiscoveryProtocol(asyncio.DatagramProtocol):
    """Responds to discover_probe broadcasts with PC name and service ports."""

    def __init__(self, pc_name: str, tcp_port: int, udp_port: int) -> None:
        self._pc_name = pc_name
        self._tcp_port = tcp_port
        self._udp_port = udp_port
        self._transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self._transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if self._transport is None:
            return
        try:
            msg = decode_json_object(data, MAX_UDP_BYTES)
        except ProtocolError:
            return

        if msg.get("type") != "discover_probe":
            return

        reply = encode_message({
            "type": "discover_reply",
            "pc_name": self._pc_name,
            "tcp_port": self._tcp_port,
            "udp_port": self._udp_port,
            "protocol_version": PROTOCOL_VERSION,
        })
        self._transport.sendto(reply, addr)


async def start_discovery_server(
    host: str,
    discovery_port: int,
    tcp_port: int,
    udp_port: int,
    pc_name: str | None = None,
) -> asyncio.DatagramTransport:
    loop = asyncio.get_running_loop()
    name = pc_name or socket.gethostname()
    transport, _ = await loop.create_datagram_endpoint(
        lambda: DiscoveryProtocol(name, tcp_port, udp_port),
        local_addr=(host, discovery_port),
        allow_broadcast=True,
    )
    logger.info("Controller discovery listener started on udp://%s:%d (%s)", host, discovery_port, name)
    return transport
