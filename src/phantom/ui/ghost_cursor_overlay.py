"""Transparent, click-through, always-on-top colored Ghost Cursor overlay.

Each connected device (phone or peer PC) gets its own colored arrow cursor and
name tag so multiple devices can point simultaneously without fighting over the
single Windows cursor.
"""

from __future__ import annotations

import ctypes
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRect, QTimer, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygon
from PySide6.QtWidgets import QApplication, QWidget

_CURSOR_PALETTE = [
    "#00D1FF",  # Cyan
    "#A855F7",  # Purple
    "#22C55E",  # Green
    "#F59E0B",  # Amber
    "#EF4444",  # Red
    "#EC4899",  # Pink
]


@dataclass
class GhostCursorState:
    session_id: str
    device_name: str
    color: str
    x: float
    y: float


class GhostCursorOverlay(QWidget):
    """Full-screen transparent overlay rendering per-device colored cursors."""

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._cursors: dict[str, GhostCursorState] = {}
        self._color_index = 0
        self._dirty = False

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._flush_repaint)
        self._timer.start(16)  # ~60 FPS repaint only when dirty

        self._sync_geometry()

    def _sync_geometry(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())

    def move_delta(self, session_id: str, device_name: str, dx: float, dy: float) -> tuple[int, int]:
        self._sync_geometry()
        w = max(self.width(), 1)
        h = max(self.height(), 1)
        state = self._cursors.get(session_id)
        if state is None:
            color = _CURSOR_PALETTE[self._color_index % len(_CURSOR_PALETTE)]
            self._color_index += 1
            state = GhostCursorState(
                session_id=session_id,
                device_name=device_name,
                color=color,
                x=w / 2.0,
                y=h / 2.0,
            )
            self._cursors[session_id] = state
        state.device_name = device_name
        state.x = max(0.0, min(float(w - 1), state.x + dx))
        state.y = max(0.0, min(float(h - 1), state.y + dy))
        self._dirty = True
        if not self.isVisible():
            self.show()
        return int(state.x), int(state.y)

    def get_position(self, session_id: str) -> tuple[int, int] | None:
        state = self._cursors.get(session_id)
        if state is None:
            return None
        return int(state.x), int(state.y)

    def remove_cursor(self, session_id: str) -> None:
        if self._cursors.pop(session_id, None) is not None:
            self._dirty = True
            if not self._cursors and self.isVisible():
                self.hide()

    def clear_all(self) -> None:
        self._cursors.clear()
        self._dirty = True
        if self.isVisible():
            self.hide()

    def _flush_repaint(self) -> None:
        if self._dirty:
            self._dirty = False
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self._cursors:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont("Segoe UI", 9, QFont.Weight.Bold)
        painter.setFont(font)

        for state in self._cursors.values():
            x = int(state.x)
            y = int(state.y)
            color = QColor(state.color)

            arrow = QPolygon([
                QPoint(x, y),
                QPoint(x, y + 20),
                QPoint(x + 5, y + 15),
                QPoint(x + 10, y + 23),
                QPoint(x + 13, y + 21),
                QPoint(x + 8, y + 13),
                QPoint(x + 15, y + 13),
            ])
            painter.setPen(QPen(QColor("#0b0e14"), 2))
            painter.setBrush(color)
            painter.drawPolygon(arrow)

            # Name tag pill next to cursor
            label = state.device_name[:18]
            metrics = painter.fontMetrics()
            tw = metrics.horizontalAdvance(label)
            th = metrics.height()
            rect = QRect(x + 16, y + 14, tw + 12, th + 4)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(rect, 6, 6)
            painter.setPen(QColor("#0b0e14"))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)

        painter.end()


def warp_real_cursor(logical_x: int, logical_y: int) -> None:
    """Move the real Windows cursor to the ghost cursor's position for clicking."""
    try:
        from PySide6.QtGui import QCursor

        QCursor.setPos(logical_x, logical_y)
    except Exception:
        try:
            ctypes.windll.user32.SetCursorPos(logical_x, logical_y)
        except Exception:
            pass
