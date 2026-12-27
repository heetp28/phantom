"""Background thread manager for the Phantom Controller TCP/UDP server."""

from __future__ import annotations

import asyncio
import json
import logging
import socket
import subprocess
import sys
import threading
import urllib.request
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
        self._engine_proc: subprocess.Popen[bytes] | None = None
        self._stop_event: asyncio.Event | None = None
        self._ready = threading.Event()
        self._error: str | None = None

        base = data_dir or (Path(__file__).resolve().parents[4] / "data")
        self._store_path = base / "controller_trusted_devices.json"
        self.pairing = PairingManager(store_path=self._store_path)

    def _find_engine_exe(self) -> Path | None:
        candidates = [
            Path(__file__).resolve().parents[4] / "assets" / "phantom_engine.exe",
            Path(__file__).resolve().parents[4] / "data" / "phantom_engine.exe",
            Path(r"D:\Heet\CodingProjects\Controller\engine\target\release\phantom_engine.exe"),
        ]
        for path in candidates:
            if path.is_file():
                return path
        return None

    def _start_engine(self) -> None:
        if self._engine_proc is not None and self._engine_proc.poll() is None:
            return
        exe = self._find_engine_exe()
        if exe is None:
            return
        try:
            creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            self._engine_proc = subprocess.Popen(
                [str(exe)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
            logger.info("Started Rust phantom_engine.exe from %s", exe)
        except Exception as exc:
            logger.warning("Could not start phantom_engine.exe: %s", exc)
            self._engine_proc = None

    def _stop_engine(self) -> None:
        proc = self._engine_proc
        self._engine_proc = None
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=2.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def _query_engine_ipc(self) -> dict[str, Any] | None:
        try:
            with urllib.request.urlopen("http://127.0.0.1:47505/status", timeout=0.35) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception:
            return None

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
        self._start_engine()
        return self.is_running

    def stop(self) -> None:
        self._stop_engine()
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
        engine = self._query_engine_ipc()
        active_sessions = (
            [
                {
                    "session_id": s.session_id,
                    "device_name": s.device_name,
                    "client_ip": s.client_ip,
                }
                for s in srv.sessions._sessions.values()
            ]
            if srv
            else []
        )
        return {
            "running": self.is_running,
            "error": self._error,
            "pc_name": socket.gethostname(),
            "local_ips": _get_local_ips(),
            "tcp_port": srv.tcp_port if srv else DEFAULT_TCP_PORT,
            "udp_port": srv.udp_port if srv else DEFAULT_UDP_PORT,
            "discovery_port": DEFAULT_DISCOVERY_PORT,
            "pairing_code": self.pairing.pairing_code,
            "active_sessions": len(active_sessions),
            "connected_clients": active_sessions,
            "trusted_devices": self.pairing.list_devices(),
            "engine_running": engine is not None,
            "engine_file_port": engine.get("file_port", 47503) if engine else 47503,
            "engine_roots": [r.get("id", "") for r in engine.get("roots", [])] if engine else [],
        }


controller_manager = ControllerServerManager()
