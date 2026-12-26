"""Windows SendInput keyboard adapter with KEYEVENTF_UNICODE text injection
and full 40-byte Win32 INPUT union."""

from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes

from .input_base import KeyboardBackend

logger = logging.getLogger(__name__)

_IS_WINDOWS = sys.platform == "win32"

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

_VK_MAP: dict[str, int] = {
    "ENTER": 0x0D,
    "BACKSPACE": 0x08,
    "TAB": 0x09,
    "ESCAPE": 0x1B,
    "SPACE": 0x20,
    "DELETE": 0x2E,
    "INSERT": 0x2D,
    "HOME": 0x24,
    "END": 0x23,
    "PAGE_UP": 0x21,
    "PAGE_DOWN": 0x22,
    "UP": 0x26,
    "DOWN": 0x28,
    "LEFT": 0x25,
    "RIGHT": 0x27,
    "CTRL": 0x11,
    "ALT": 0x12,
    "SHIFT": 0x10,
    "WIN": 0x5B,
    "CAPS_LOCK": 0x14,
    "PRINT_SCREEN": 0x2C,
    "VOLUME_MUTE": 0xAD,
    "VOLUME_DOWN": 0xAE,
    "VOLUME_UP": 0xAF,
    "MEDIA_NEXT": 0xB0,
    "MEDIA_PREV": 0xB1,
    "MEDIA_PLAY_PAUSE": 0xB3,
    **{f"F{i}": 0x6F + i for i in range(1, 13)},
    **{ch: ord(ch) for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"},
    **{ch: ord(ch) for ch in "0123456789"},
}

_EXTENDED_KEYS = frozenset({
    "DELETE", "INSERT", "HOME", "END", "PAGE_UP", "PAGE_DOWN",
    "UP", "DOWN", "LEFT", "RIGHT", "WIN",
})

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


class WindowsKeyboardBackend(KeyboardBackend):
    def __init__(self, enabled: bool = True) -> None:
        self._enabled = enabled and _IS_WINDOWS
        self._held_keys: set[str] = set()

    def _send_vk(self, vk: int, flags: int) -> None:
        if not self._enabled:
            return
        inp = _INPUT(
            type=INPUT_KEYBOARD,
            union=_INPUT_UNION(
                ki=_KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)
            ),
        )
        sent = ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))
        if sent != 1:
            logger.warning(
                "SendInput (vk=0x%02X) sent %d/1 events (sizeof=%d, err=%d)",
                vk,
                sent,
                ctypes.sizeof(_INPUT),
                ctypes.GetLastError(),
            )

    def _send_unicode_unit(self, code_unit: int) -> None:
        if not self._enabled:
            return
        down = _INPUT(
            type=INPUT_KEYBOARD,
            union=_INPUT_UNION(
                ki=_KEYBDINPUT(wVk=0, wScan=code_unit, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0)
            ),
        )
        up = _INPUT(
            type=INPUT_KEYBOARD,
            union=_INPUT_UNION(
                ki=_KEYBDINPUT(
                    wVk=0,
                    wScan=code_unit,
                    dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP,
                    time=0,
                    dwExtraInfo=0,
                )
            ),
        )
        arr = (_INPUT * 2)(down, up)
        sent = ctypes.windll.user32.SendInput(2, arr, ctypes.sizeof(_INPUT))
        if sent != 2:
            logger.warning(
                "SendInput (unicode=0x%04X) sent %d/2 events (sizeof=%d, err=%d)",
                code_unit,
                sent,
                ctypes.sizeof(_INPUT),
                ctypes.GetLastError(),
            )

    def type_text(self, text: str) -> None:
        for ch in text:
            if ch == "\r":
                continue
            if ch == "\n":
                self.key_event("ENTER", "tap")
                continue
            encoded = ch.encode("utf-16-le")
            for i in range(0, len(encoded), 2):
                unit = encoded[i] | (encoded[i + 1] << 8)
                self._send_unicode_unit(unit)

    def key_event(self, key: str, action: str) -> None:
        vk = _VK_MAP.get(key)
        if vk is None:
            return
        ext = KEYEVENTF_EXTENDEDKEY if key in _EXTENDED_KEYS else 0
        if action == "down":
            self._held_keys.add(key)
            self._send_vk(vk, ext)
        elif action == "up":
            self._held_keys.discard(key)
            self._send_vk(vk, ext | KEYEVENTF_KEYUP)
        elif action == "tap":
            self._send_vk(vk, ext)
            self._send_vk(vk, ext | KEYEVENTF_KEYUP)

    def release_all(self) -> None:
        for key in list(self._held_keys):
            vk = _VK_MAP.get(key)
            if vk is not None:
                ext = KEYEVENTF_EXTENDEDKEY if key in _EXTENDED_KEYS else 0
                self._send_vk(vk, ext | KEYEVENTF_KEYUP)
        self._held_keys.clear()
