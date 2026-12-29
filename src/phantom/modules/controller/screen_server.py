"""Lightweight PC screen snapshot HTTP server using PySide6 (zero extra deps).

Serves live JPEG frames on http://0.0.0.0:47507/frame.jpg for the mobile
Screen Peek viewer.
"""

from __future__ import annotations

import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

logger = logging.getLogger(__name__)

DEFAULT_SCREEN_PORT = 47507

_latest_jpeg: bytes = b""
_last_viewer_ts: float = 0.0
_frame_lock = threading.Lock()


def update_latest_frame(jpeg_bytes: bytes) -> None:
    global _latest_jpeg
    with _frame_lock:
        _latest_jpeg = jpeg_bytes


def has_active_viewer(within_seconds: float = 3.0) -> bool:
    return (time.monotonic() - _last_viewer_ts) <= within_seconds


class _ScreenHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        global _last_viewer_ts
        if self.path.startswith("/stream"):
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                last_sent = b""
                while True:
                    _last_viewer_ts = time.monotonic()
                    with _frame_lock:
                        data = _latest_jpeg
                    if data and data is not last_sent:
                        last_sent = data
                        self.wfile.write(
                            b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                            + str(len(data)).encode("ascii")
                            + b"\r\n\r\n"
                            + data
                            + b"\r\n"
                        )
                        self.wfile.flush()
                    time.sleep(0.05)
            except OSError:
                return
            return

        if self.path.startswith("/frame"):
            _last_viewer_ts = time.monotonic()
            with _frame_lock:
                data = _latest_jpeg
            if not data:
                self.send_response(503)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_response(404)
        self.end_headers()

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        pass


class ScreenPeekServer:
    def __init__(self, port: int = DEFAULT_SCREEN_PORT) -> None:
        self._port = port
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._httpd is not None

    def start(self) -> bool:
        if self._httpd is not None:
            return True
        try:
            httpd = ThreadingHTTPServer(("0.0.0.0", self._port), _ScreenHandler)
            self._httpd = httpd
            self._thread = threading.Thread(
                target=httpd.serve_forever,
                name="PhantomScreenPeek",
                daemon=True,
            )
            self._thread.start()
            logger.info("Screen peek server listening on http://0.0.0.0:%d/frame.jpg", self._port)
            return True
        except OSError as exc:
            logger.warning("Screen peek server failed on port %d: %s", self._port, exc)
            return False

    def stop(self) -> None:
        if self._httpd is not None:
            try:
                self._httpd.shutdown()
                self._httpd.server_close()
            except Exception:
                pass
            self._httpd = None
        self._thread = None
