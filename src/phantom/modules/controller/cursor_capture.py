"""Zero-dependency Windows desktop capture that draws the REAL OS cursor.

Uses Win32 BitBlt + GetCursorInfo + GetIconInfo + DrawIconEx so the actual
cursor shape (arrow, I-beam, hand, resize, custom theme) renders at the exact
physical pixel position with zero DPI drift.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

_IS_WINDOWS = sys.platform == "win32"

SRCCOPY = 0x00CC0020
CAPTUREBLT = 0x40000000
CURSOR_SHOWING = 0x00000001
DI_NORMAL = 0x0003
DIB_RGB_COLORS = 0
BI_RGB = 0
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXSCREEN = 0
SM_CYSCREEN = 1

if _IS_WINDOWS:
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

    class _POINT(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    class _CURSORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("hCursor", wintypes.HANDLE),
            ("ptScreenPos", _POINT),
        ]

    class _ICONINFO(ctypes.Structure):
        _fields_ = [
            ("fIcon", wintypes.BOOL),
            ("xHotspot", wintypes.DWORD),
            ("yHotspot", wintypes.DWORD),
            ("hbmMask", wintypes.HBITMAP),
            ("hbmColor", wintypes.HBITMAP),
        ]

    class _BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD),
            ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    class _BITMAPINFO(ctypes.Structure):
        _fields_ = [("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]

    _user32.GetCursorInfo.argtypes = [ctypes.POINTER(_CURSORINFO)]
    _user32.GetCursorInfo.restype = wintypes.BOOL
    _user32.GetIconInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ICONINFO)]
    _user32.GetIconInfo.restype = wintypes.BOOL
    _user32.DrawIconEx.argtypes = [
        wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.HANDLE,
        ctypes.c_int, ctypes.c_int, wintypes.UINT, wintypes.HBRUSH, wintypes.UINT,
    ]
    _user32.DrawIconEx.restype = wintypes.BOOL
    _gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]


def capture_screen_with_real_cursor() -> tuple[bytes, int, int] | None:
    """Capture primary monitor as (bgra_bytes, width, height) with the real OS cursor."""
    if not _IS_WINDOWS:
        return None

    w = int(_user32.GetSystemMetrics(SM_CXSCREEN))
    h = int(_user32.GetSystemMetrics(SM_CYSCREEN))
    if w <= 0 or h <= 0:
        return None

    hwnd_dc = _user32.GetDC(None)
    if not hwnd_dc:
        return None
    mem_dc = _gdi32.CreateCompatibleDC(hwnd_dc)
    hbmp = _gdi32.CreateCompatibleBitmap(hwnd_dc, w, h)
    old_obj = _gdi32.SelectObject(mem_dc, hbmp)

    try:
        _gdi32.BitBlt(mem_dc, 0, 0, w, h, hwnd_dc, 0, 0, SRCCOPY | CAPTUREBLT)

        # Draw the actual Windows cursor (exact shape + exact physical hotspot).
        ci = _CURSORINFO()
        ci.cbSize = ctypes.sizeof(_CURSORINFO)
        if _user32.GetCursorInfo(ctypes.byref(ci)) and (ci.flags & CURSOR_SHOWING) and ci.hCursor:
            ii = _ICONINFO()
            hot_x = 0
            hot_y = 0
            if _user32.GetIconInfo(ci.hCursor, ctypes.byref(ii)):
                hot_x = int(ii.xHotspot)
                hot_y = int(ii.yHotspot)
                if ii.hbmMask:
                    _gdi32.DeleteObject(ii.hbmMask)
                if ii.hbmColor:
                    _gdi32.DeleteObject(ii.hbmColor)
            draw_x = int(ci.ptScreenPos.x) - hot_x
            draw_y = int(ci.ptScreenPos.y) - hot_y
            _user32.DrawIconEx(mem_dc, draw_x, draw_y, ci.hCursor, 0, 0, 0, None, DI_NORMAL)

        bmi = _BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h  # top-down DIB
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB

        buf_len = w * h * 4
        buf = ctypes.create_string_buffer(buf_len)
        _gdi32.GetDIBits(mem_dc, hbmp, 0, h, buf, ctypes.byref(bmi), DIB_RGB_COLORS)
        return buf.raw, w, h
    finally:
        _gdi32.SelectObject(mem_dc, old_obj)
        _gdi32.DeleteObject(hbmp)
        _gdi32.DeleteDC(mem_dc)
        _user32.ReleaseDC(None, hwnd_dc)
