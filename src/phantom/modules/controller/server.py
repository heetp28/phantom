"""Asyncio TCP/UDP companion server with deadman release-all watchdog."""

from __future__ import annotations

import asyncio
import logging
import socket
import time
from dataclasses import dataclass
from typing import Any

from .discovery import start_discovery_server
from .input_base import InputHub
from .pairing import PairingError, PairingManager
from .protocol import (
    AUTHENTICATED_TYPES,
    DEFAULT_DISCOVERY_PORT,
    DEFAULT_TCP_PORT,
    DEFAULT_UDP_PORT,
    MAX_SCROLL_DELTA,
    MAX_TCP_LINE_BYTES,
    MAX_UDP_BYTES,
    ProtocolError,
    decode_json_object,
    encode_message,
    encode_tcp_line,
    error_response,
    parse_controller_state,
    parse_gamepad_mapping,
    parse_key_event,
    parse_mouse_click,
    parse_mouse_delta,
    parse_sequence,
    parse_text_input,
)
from .session import Session, SessionManager

logger = logging.getLogger(__name__)


@dataclass
class ServerConfig:
    host: str = "0.0.0.0"
    tcp_port: int = DEFAULT_TCP_PORT
    udp_port: int = DEFAULT_UDP_PORT
    discovery_port: int = DEFAULT_DISCOVERY_PORT
    deadman_timeout_ms: int = 500
    max_tcp_line_bytes: int = MAX_TCP_LINE_BYTES
    max_udp_bytes: int = MAX_UDP_BYTES
    pc_name: str | None = None


class _UdpInputProtocol(asyncio.DatagramProtocol):
    def __init__(self, server: PhantomServer) -> None:
        self._server = server
        self._transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self._transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        reply = self._server.handle_udp_datagram(data, addr)
        if reply is not None and self._transport is not None:
            self._transport.sendto(reply, addr)


class PhantomServer:
    """Coordinates TCP control, UDP input stream, LAN discovery, and safety watchdog."""

    def __init__(
        self,
        config: ServerConfig,
        pairing: PairingManager,
        inputs: InputHub,
    ) -> None:
        self.config = config
        self.pairing = pairing
        self.inputs = inputs
        self.sessions = SessionManager(deadman_timeout_ms=config.deadman_timeout_ms)

        self._tcp_server: asyncio.AbstractServer | None = None
        self._udp_transport: asyncio.DatagramTransport | None = None
        self._discovery_transport: asyncio.DatagramTransport | None = None
        self._watchdog_task: asyncio.Task[None] | None = None
        self._stopped = asyncio.Event()
        self.ghost_callback: Any = None  # optional (event, session_id, device_name, a, b)
        self.ghost_disconnect_callback: Any = None  # optional (session_id)
        self.peer_permission_callback: Any = None  # optional (pc_name, ip, mode) -> bool

    @property
    def tcp_port(self) -> int:
        if self._tcp_server and self._tcp_server.sockets:
            return int(self._tcp_server.sockets[0].getsockname()[1])
        return self.config.tcp_port

    @property
    def udp_port(self) -> int:
        if self._udp_transport:
            sockname = self._udp_transport.get_extra_info("sockname")
            if sockname:
                return int(sockname[1])
        return self.config.udp_port

    async def start(self) -> None:
        loop = asyncio.get_running_loop()
        self._stopped.clear()

        self._tcp_server = await asyncio.start_server(
            self._handle_tcp_client,
            host=self.config.host,
            port=self.config.tcp_port,
        )
        self._udp_transport, _ = await loop.create_datagram_endpoint(
            lambda: _UdpInputProtocol(self),
            local_addr=(self.config.host, self.config.udp_port),
        )
        if self.config.discovery_port > 0:
            self._discovery_transport = await start_discovery_server(
                host=self.config.host,
                discovery_port=self.config.discovery_port,
                tcp_port=self.tcp_port,
                udp_port=self.udp_port,
                pc_name=self.config.pc_name or socket.gethostname(),
            )
        self._watchdog_task = asyncio.create_task(self._deadman_loop())
        logger.info(
            "Controller server listening on tcp://%s:%d and udp://%s:%d",
            self.config.host,
            self.tcp_port,
            self.config.host,
            self.udp_port,
        )

    async def stop(self) -> None:
        self._stopped.set()
        if self._watchdog_task:
            self._watchdog_task.cancel()
            try:
                await self._watchdog_task
            except asyncio.CancelledError:
                pass
            self._watchdog_task = None

        if self._discovery_transport:
            self._discovery_transport.close()
            self._discovery_transport = None
        if self._udp_transport:
            self._udp_transport.close()
            self._udp_transport = None
        if self._tcp_server:
            self._tcp_server.close()
            await self._tcp_server.wait_closed()
            self._tcp_server = None

        self.inputs.release_all()
        logger.info("Controller server stopped; all inputs released.")

    async def _deadman_loop(self) -> None:
        interval = max(0.05, min(0.1, self.sessions.deadman_timeout_seconds / 4))
        while not self._stopped.is_set():
            await asyncio.sleep(interval)
            for session in self.sessions.expired_active_sessions():
                logger.warning(
                    "Deadman timeout for session %s (%s); releasing all inputs.",
                    session.session_id,
                    session.device_name,
                )
                self.inputs.release_all()
                session.released = True

    async def _handle_tcp_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        peer = writer.get_extra_info("peername")
        client_ip = str(peer[0]) if peer else "unknown"
        sock = writer.get_extra_info("socket")
        if sock is not None:
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
        bound_session: Session | None = None
        logger.info("Controller TCP connection opened from %s", peer)

        try:
            while True:
                line = await reader.readline()
                if not line:
                    break
                if len(line) > self.config.max_tcp_line_bytes:
                    await self._send_tcp(
                        writer,
                        error_response("payload_too_large", "TCP message line too large."),
                    )
                    continue
                reply, bound_session = self._process_tcp_message(
                    line.rstrip(b"\r\n"),
                    client_ip,
                    bound_session,
                )
                if reply is not None:
                    await self._send_tcp(writer, reply)
        except (ConnectionResetError, BrokenPipeError, asyncio.IncompleteReadError):
            logger.debug("Controller TCP client %s disconnected abruptly", peer)
        finally:
            if bound_session is not None:
                if callable(self.ghost_disconnect_callback):
                    self.ghost_disconnect_callback(bound_session.session_id)
                self.sessions.remove(bound_session.session_id)
                if self.sessions.active_count() == 0:
                    self.inputs.release_all()
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    @staticmethod
    async def _send_tcp(writer: asyncio.StreamWriter, payload: dict[str, Any]) -> None:
        writer.write(encode_tcp_line(payload))
        await writer.drain()

    def _process_tcp_message(
        self,
        raw: bytes,
        client_ip: str,
        bound_session: Session | None,
    ) -> tuple[dict[str, Any] | None, Session | None]:
        try:
            msg = decode_json_object(raw, self.config.max_tcp_line_bytes)
            msg_type = msg["type"]

            if msg_type == "peer_request":
                peer_name = str(msg.get("pc_name", "Peer PC"))[:64]
                mode = str(msg.get("mode", "view"))
                allowed = False
                if callable(self.peer_permission_callback):
                    try:
                        allowed = bool(self.peer_permission_callback(peer_name, client_ip, mode))
                    except Exception:
                        allowed = False
                if not allowed:
                    return {
                        "type": "peer_response",
                        "ok": False,
                        "message": "Peer access denied by user.",
                    }, bound_session
                if bound_session is not None:
                    self.sessions.remove(bound_session.session_id)
                session = self.sessions.create(f"peer_{peer_name}", peer_name, client_ip)
                return {
                    "type": "peer_response",
                    "ok": True,
                    "session_id": session.session_id,
                    "pc_name": self.config.pc_name or socket.gethostname(),
                    "mode": mode,
                    "screen_port": 47507,
                    "udp_port": self.udp_port,
                }, session

            if msg_type == "pair_request":
                device, is_new = self.pairing.authenticate_or_pair(
                    client_ip=client_ip,
                    device_id=msg.get("device_id", ""),
                    device_name=msg.get("device_name", "Android Device"),
                    pairing_code=msg.get("pairing_code"),
                    device_token=msg.get("device_token"),
                )
                if bound_session is not None:
                    self.sessions.remove(bound_session.session_id)
                session = self.sessions.create(device.device_id, device.device_name, client_ip)
                response: dict[str, Any] = {
                    "type": "pair_response",
                    "ok": True,
                    "session_id": session.session_id,
                    "pc_name": self.config.pc_name or socket.gethostname(),
                    "udp_port": self.udp_port,
                }
                if is_new:
                    response["device_token"] = device.token
                return response, session

            if msg_type not in AUTHENTICATED_TYPES:
                return error_response("unknown_type", f"Unknown message type {msg_type!r}."), bound_session

            session = self._resolve_session(msg, bound_session)
            if session is None:
                return error_response("unauthorized", "Valid authenticated session required."), bound_session

            session.touch()
            reply = self._dispatch_authenticated(msg_type, msg, session, is_udp=False)
            return reply, session

        except PairingError as exc:
            logger.warning("Pairing rejected from %s: %s (%s)", client_ip, exc.message, exc.code)
            return {
                "type": "pair_response",
                "ok": False,
                "error": exc.code,
                "message": exc.message,
            }, bound_session
        except ProtocolError as exc:
            return error_response(exc.code, exc.message), bound_session

    def handle_udp_datagram(self, data: bytes, addr: tuple[str, int]) -> bytes | None:
        try:
            msg = decode_json_object(data, self.config.max_udp_bytes)
            msg_type = msg["type"]
            if msg_type not in AUTHENTICATED_TYPES:
                return None
            session = self.sessions.get(msg.get("session_id"))
            if session is None:
                return None
            seq = parse_sequence(msg)
            if not session.accept_sequence(msg_type, seq):
                return None
            session.touch()
            reply = self._dispatch_authenticated(msg_type, msg, session, is_udp=True)
            return encode_message(reply) if reply is not None else None
        except ProtocolError:
            return None

    def _resolve_session(self, msg: dict[str, Any], bound_session: Session | None) -> Session | None:
        session_id = msg.get("session_id")
        if session_id is not None:
            session = self.sessions.get(session_id)
            if bound_session is not None and session is not bound_session:
                return None
            return session
        return bound_session

    def _dispatch_authenticated(
        self,
        msg_type: str,
        msg: dict[str, Any],
        session: Session,
        *,
        is_udp: bool,
    ) -> dict[str, Any] | None:
        if msg_type == "ping":
            return {
                "type": "pong",
                "session_id": session.session_id,
                "client_timestamp_ms": msg.get("timestamp_ms"),
                "server_timestamp_ms": int(time.time() * 1000),
            }
        if msg_type == "pong":
            return None

        if msg_type == "controller_state":
            state = parse_controller_state(msg)
            self.inputs.gamepad.apply_state(state)
            has_active = (
                bool(state.buttons)
                or state.triggers.l2 > 0.0
                or state.triggers.r2 > 0.0
                or state.left_stick.x != 0.0
                or state.left_stick.y != 0.0
                or state.right_stick.x != 0.0
                or state.right_stick.y != 0.0
            )
            session.released = not has_active
            return None

        if msg_type == "mouse_move":
            dx, dy = parse_mouse_delta(msg)
            self.inputs.mouse.move(dx, dy)
            return None

        if msg_type == "mouse_scroll":
            dx, dy = parse_mouse_delta(msg, limit=MAX_SCROLL_DELTA)
            self.inputs.mouse.scroll(dx, dy)
            return None

        if msg_type == "mouse_click":
            button, action = parse_mouse_click(msg)
            self.inputs.mouse.click(button, action)
            if action == "down":
                session.released = False
            return None if is_udp else {"type": "ack", "for": "mouse_click"}

        if msg_type == "ghost_cursor_move":
            dx, dy = parse_mouse_delta(msg)
            if callable(self.ghost_callback):
                self.ghost_callback("move", session.session_id, session.device_name, dx, dy)
            return None

        if msg_type == "ghost_cursor_click":
            button, action = parse_mouse_click(msg)
            if callable(self.ghost_callback):
                self.ghost_callback("click", session.session_id, session.device_name, button, action)
            else:
                self.inputs.mouse.click(button, action)
            return None if is_udp else {"type": "ack", "for": "ghost_cursor_click"}

        if msg_type == "text_input":
            text = parse_text_input(msg)
            self.inputs.keyboard.type_text(text)
            return None if is_udp else {"type": "ack", "for": "text_input", "length": len(text)}

        if msg_type == "key":
            key, action = parse_key_event(msg)
            self.inputs.keyboard.key_event(key, action)
            if action == "down":
                session.released = False
            return None if is_udp else {"type": "ack", "for": "key", "key": key, "action": action}

        if msg_type == "set_gamepad_mapping":
            button_map, trigger_map, speed = parse_gamepad_mapping(msg)
            updater = getattr(self.inputs.gamepad, "update_mapping", None)
            if callable(updater):
                updater(
                    button_map=button_map,
                    trigger_mouse_map=trigger_map,
                    right_stick_speed=speed,
                )
            return None if is_udp else {"type": "ack", "for": "set_gamepad_mapping"}

        if msg_type == "clipboard_set":
            from .input_clipboard import set_clipboard_text
            text = parse_text_input(msg)
            ok = set_clipboard_text(text)
            return None if is_udp else {"type": "ack", "for": "clipboard_set", "ok": ok}

        if msg_type == "clipboard_get":
            from .input_clipboard import get_clipboard_text
            return {
                "type": "clipboard_data",
                "session_id": session.session_id,
                "text": get_clipboard_text()[:4096],
            }

        if msg_type == "bookmarks_list":
            try:
                from phantom.modules.launcher.manager import get_all_launcher_items
                items = get_all_launcher_items()
            except Exception:
                items = {}
            return {
                "type": "bookmarks_data",
                "session_id": session.session_id,
                "bookmarks": items,
            }

        if msg_type == "bookmark_open":
            category = str(msg.get("category", "URLs"))
            target = str(msg.get("target", ""))
            ok = False
            if target:
                try:
                    from phantom.modules.launcher.manager import launch_target
                    ok, _ = launch_target(target, category)
                except Exception:
                    ok = False
            return None if is_udp else {"type": "ack", "for": "bookmark_open", "ok": ok}

        if msg_type == "quick_action":
            action = str(msg.get("action", "")).lower()
            ok = False
            if action == "lock_pc":
                import ctypes
                try:
                    ok = bool(ctypes.windll.user32.LockWorkStation())
                except Exception:
                    ok = False
            elif action == "task_manager":
                self.inputs.keyboard.key_event("CTRL", "down")
                self.inputs.keyboard.key_event("SHIFT", "down")
                self.inputs.keyboard.key_event("ESCAPE", "tap")
                self.inputs.keyboard.key_event("SHIFT", "up")
                self.inputs.keyboard.key_event("CTRL", "up")
                ok = True
            elif action == "snip":
                self.inputs.keyboard.key_event("WIN", "down")
                self.inputs.keyboard.key_event("SHIFT", "down")
                self.inputs.keyboard.key_event("S", "tap")
                self.inputs.keyboard.key_event("SHIFT", "up")
                self.inputs.keyboard.key_event("WIN", "up")
                ok = True
            elif action == "alt_tab":
                self.inputs.keyboard.key_event("ALT", "down")
                self.inputs.keyboard.key_event("TAB", "tap")
                self.inputs.keyboard.key_event("ALT", "up")
                ok = True
            elif action == "show_desktop":
                self.inputs.keyboard.key_event("WIN", "down")
                self.inputs.keyboard.key_event("D", "tap")
                self.inputs.keyboard.key_event("WIN", "up")
                ok = True
            return None if is_udp else {"type": "ack", "for": "quick_action", "action": action, "ok": ok}

        if msg_type == "release_all":
            self.inputs.release_all()
            session.released = True
            return None if is_udp else {"type": "ack", "for": "release_all"}

        return None
