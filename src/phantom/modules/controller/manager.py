"""Background thread manager for the Phantom Controller TCP/UDP server."""

from __future__ import annotations

import asyncio
import logging
import socket
import threading
from pathlib import Path
from typing import Any

from .bluetooth_server import BluetoothRfcommServer
from .input_base import InputHub
from .input_gamepad import KeyboardMouseGamepadBackend
from .input_keyboard import WindowsKeyboardBackend
from .input_mouse import WindowsMouseBackend
from .pairing import PairingManager
from .protocol import DEFAULT_DISCOVERY_PORT, DEFAULT_TCP_PORT, DEFAULT_UDP_PORT
from .server import PhantomServer, ServerConfig

logger = logging.getLogger(__name__)


def _get_local_ips() -> list[str]:
    ips: list[str] = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if ip not in ips and not ip.startswith("127."):
                ips.append(ip)
    except OSError:
        pass
    return ips or ["127.0.0.1"]


class ControllerServerManager:
    """Runs PhantomServer in a dedicated asyncio daemon thread inside Phantom Cockpit."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._server: PhantomServer | None = None
        self._bt_server: BluetoothRfcommServer | None = None
        self._stop_event: asyncio.Event | None = None
        self._ready = threading.Event()
        self._error: str | None = None

        base = data_dir or (Path(__file__).resolve().parents[4] / "data")
        self._store_path = base / "controller_trusted_devices.json"
        self.pairing = PairingManager(store_path=self._store_path)

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and self._server is not None

    def start(
        self,
        tcp_port: int = DEFAULT_TCP_PORT,
        udp_port: int = DEFAULT_UDP_PORT,
        discovery_port: int = DEFAULT_DISCOVERY_PORT,
    ) -> bool:
        with self._lock:
            if self.is_running:
                return True
            self._error = None
            self._ready.clear()

            def _runner() -> None:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                self._loop = loop
                self._stop_event = asyncio.Event()
                try:
                    mouse = WindowsMouseBackend(enabled=True)
                    keyboard = WindowsKeyboardBackend(enabled=True)
                    gamepad = KeyboardMouseGamepadBackend(keyboard=keyboard, mouse=mouse)
                    inputs = InputHub(mouse=mouse, keyboard=keyboard, gamepad=gamepad)
                    cfg = ServerConfig(
                        host="0.0.0.0",
                        tcp_port=tcp_port,
                        udp_port=udp_port,
                        discovery_port=discovery_port,
                    )
                    self._server = PhantomServer(cfg, self.pairing, inputs)
                    loop.run_until_complete(self._server.start())
                    bt = BluetoothRfcommServer(self._server, channel=4)
                    if bt.start():
                        self._bt_server = bt
                    self._ready.set()
                    loop.run_until_complete(self._stop_event.wait())
                except Exception as exc:
                    self._error = str(exc)
                    logger.warning("Controller server error: %s", exc)
                    self._ready.set()
                finally:
                    if self._bt_server is not None:
                        self._bt_server.stop()
                        self._bt_server = None
                    if self._server is not None:
                        try:
                            loop.run_until_complete(self._server.stop())
                        except Exception:
                            pass
                        self._server = None
                    loop.close()
                    self._loop = None
                    self._stop_event = None

            self._thread = threading.Thread(target=_runner, name="PhantomController", daemon=True)
            self._thread.start()

        self._ready.wait(timeout=3.0)
        return self.is_running

    def stop(self) -> None:
        with self._lock:
            loop = self._loop
            stop_event = self._stop_event
            thread = self._thread
        if loop is not None and stop_event is not None:
            loop.call_soon_threadsafe(stop_event.set)
        if thread is not None:
            thread.join(timeout=3.0)
        with self._lock:
            self._thread = None

    def rotate_pairing_code(self) -> str:
        return self.pairing.rotate_code()

    def revoke_device(self, device_id: str) -> bool:
        return self.pairing.revoke_device(device_id)

    def release_all(self) -> None:
        srv = self._server
        loop = self._loop
        if srv is not None and loop is not None:
            loop.call_soon_threadsafe(srv.inputs.release_all)

    def get_status(self) -> dict[str, Any]:
        srv = self._server
        return {
            "running": self.is_running,
            "error": self._error,
            "pc_name": socket.gethostname(),
            "local_ips": _get_local_ips(),
            "tcp_port": srv.tcp_port if srv else DEFAULT_TCP_PORT,
            "udp_port": srv.udp_port if srv else DEFAULT_UDP_PORT,
            "discovery_port": DEFAULT_DISCOVERY_PORT,
            "pairing_code": self.pairing.pairing_code,
            "active_sessions": srv.sessions.active_count() if srv else 0,
            "trusted_devices": self.pairing.list_devices(),
        }


controller_manager = ControllerServerManager()
