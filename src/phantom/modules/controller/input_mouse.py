"""Windows SendInput mouse adapter with DPI awareness, sub-pixel accumulation,
and full 40-byte Win32 INPUT union."""

from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes

from .input_base import MouseBackend

logger = logging.getLogger(__name__)

_IS_WINDOWS = sys.platform == "win32"

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000
WHEEL_DELTA = 120

if _IS_WINDOWS:
    ULONG_PTR = ctypes.c_size_t

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [
            ("mi", _MOUSEINPUT),
            ("ki", _KEYBDINPUT),
            ("hi", _HARDWAREINPUT),
        ]

    class _INPUT(ctypes.Structure):
        _fields_ = [
            ("type", wintypes.DWORD),
            ("union", _INPUT_UNION),
        ]

    def _enable_dpi_awareness() -> None:
        try:
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


class WindowsMouseBackend(MouseBackend):
    _BUTTON_FLAGS = {
        "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
        "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
        "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
    }

    def __init__(self, enabled: bool = True) -> None:
        self._enabled = enabled and _IS_WINDOWS
        self._acc_x = 0.0
        self._acc_y = 0.0
        self._acc_scroll_x = 0.0
        self._acc_scroll_y = 0.0
        self._held_buttons: set[str] = set()
        if self._enabled:
            _enable_dpi_awareness()

    def _send(self, flags: int, dx: int = 0, dy: int = 0, mouse_data: int = 0) -> None:
        if not self._enabled:
            return
        inp = _INPUT(
            type=INPUT_MOUSE,
            union=_INPUT_UNION(
                mi=_MOUSEINPUT(
                    dx=dx,
                    dy=dy,
                    mouseData=wintypes.DWORD(mouse_data & 0xFFFFFFFF),
                    dwFlags=flags,
                    time=0,
                    dwExtraInfo=0,
                )
            ),
        )
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))

    def move(self, dx: float, dy: float) -> None:
        self._acc_x += dx
        self._acc_y += dy
        ix = int(self._acc_x)
        iy = int(self._acc_y)
        if ix == 0 and iy == 0:
            return
        self._acc_x -= ix
        self._acc_y -= iy
        self._send(MOUSEEVENTF_MOVE, dx=ix, dy=iy)

    def click(self, button: str, action: str) -> None:
        down_flag, up_flag = self._BUTTON_FLAGS[button]
        if action == "down":
            self._held_buttons.add(button)
            self._send(down_flag)
        elif action == "up":
            self._held_buttons.discard(button)
            self._send(up_flag)
        elif action == "tap":
            self._send(down_flag)
            self._send(up_flag)
        elif action == "double":
            self._send(down_flag)
            self._send(up_flag)
            self._send(down_flag)
            self._send(up_flag)

    def scroll(self, dx: float, dy: float) -> None:
        self._acc_scroll_x += dx * WHEEL_DELTA
        self._acc_scroll_y += dy * WHEEL_DELTA
        ix = int(self._acc_scroll_x)
        iy = int(self._acc_scroll_y)
        if iy != 0:
            self._acc_scroll_y -= iy
            self._send(MOUSEEVENTF_WHEEL, mouse_data=iy)
        if ix != 0:
            self._acc_scroll_x -= ix
            self._send(MOUSEEVENTF_HWHEEL, mouse_data=ix)

    def release_all(self) -> None:
        for button in list(self._held_buttons):
            _, up_flag = self._BUTTON_FLAGS[button]
            self._send(up_flag)
        self._held_buttons.clear()
        self._acc_x = 0.0
        self._acc_y = 0.0
        self._acc_scroll_x = 0.0
        self._acc_scroll_y = 0.0
