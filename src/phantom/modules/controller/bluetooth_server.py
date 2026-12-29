"""Optional Bluetooth Classic (RFCOMM) server using Python's stdlib AF_BLUETOOTH."""

from __future__ import annotations

import logging
import socket
import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .server import PhantomServer

logger = logging.getLogger(__name__)

DEFAULT_BT_CHANNEL = 4


class BluetoothRfcommServer:
    """Listens on an RFCOMM channel and routes JSON lines into PhantomServer."""

    def __init__(self, server: PhantomServer, channel: int = DEFAULT_BT_CHANNEL) -> None:
        self._server = server
        self._channel = channel
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def channel(self) -> int:
        return self._channel

    def start(self) -> bool:
        if not hasattr(socket, "AF_BLUETOOTH") or not hasattr(socket, "BTPROTO_RFCOMM"):
            logger.info("Bluetooth RFCOMM not supported in this Python build.")
            return False
        if self._running:
            return True
        try:
            sock = socket.socket(
                socket.AF_BLUETOOTH,
                socket.SOCK_STREAM,
                socket.BTPROTO_RFCOMM,
            )
            sock.bind(("00:00:00:00:00:00", self._channel))
            sock.listen(4)
            sock.settimeout(1.0)
            self._sock = sock
            self._running = True
            self._thread = threading.Thread(
                target=self._accept_loop,
                name="PhantomBluetooth",
                daemon=True,
            )
            self._thread.start()
            logger.info("Bluetooth RFCOMM server listening on channel %d", self._channel)
            return True
        except OSError as exc:
            logger.warning("Bluetooth RFCOMM server unavailable (channel %d): %s", self._channel, exc)
            self._sock = None
            self._running = False
            return False

    def stop(self) -> None:
        self._running = False
        sock = self._sock
        self._sock = None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)

    def _accept_loop(self) -> None:
        while self._running and self._sock is not None:
            try:
                client, addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            bt_addr = str(addr[0]) if addr else "bluetooth"
            logger.info("Bluetooth client connected from %s", bt_addr)
            threading.Thread(
                target=self._handle_client,
                args=(client, bt_addr),
                name=f"PhantomBT-{bt_addr}",
                daemon=True,
            ).start()

    def _handle_client(self, client: socket.socket, bt_addr: str) -> None:
        from .protocol import encode_tcp_line

        bound_session = None
        buffer = b""
        client.settimeout(1.0)
        try:
            while self._running:
                try:
                    chunk = client.recv(4096)
                except socket.timeout:
                    continue
                if not chunk:
                    break
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    line = line.rstrip(b"\r")
                    if not line:
                        continue
                    reply, bound_session = self._server._process_tcp_message(
                        line,
                        f"bt:{bt_addr}",
                        bound_session,
                    )
                    if reply is not None:
                        client.sendall(encode_tcp_line(reply))
        except OSError:
            pass
        finally:
            if bound_session is not None:
                self._server.sessions.remove(bound_session.session_id)
                self._server.inputs.release_all()
            try:
                client.close()
            except OSError:
                pass
            logger.info("Bluetooth client %s disconnected; all inputs released.", bt_addr)
