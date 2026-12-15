"""Windows DWM dark titlebar and flicker-free always-on-top window helpers."""

from __future__ import annotations

import ctypes
import sys

HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010

DWMWA_USE_IMMERSIVE_DARK_MODE_20 = 20
DWMWA_USE_IMMERSIVE_DARK_MODE_19 = 19


def set_dark_titlebar(hwnd: int, dark: bool = True) -> None:
    """Enable or disable Windows 10/11 dark window titlebar safely."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        dwmapi = ctypes.windll.dwmapi
        value = ctypes.c_int(1 if dark else 0)
        res = dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd),
            ctypes.c_uint(DWMWA_USE_IMMERSIVE_DARK_MODE_20),
            ctypes.byref(value),
            ctypes.sizeof(value),
        )
        if res != 0:
            dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(DWMWA_USE_IMMERSIVE_DARK_MODE_19),
                ctypes.byref(value),
                ctypes.sizeof(value),
            )
    except Exception:
        pass


def set_window_topmost(hwnd: int, topmost: bool = True) -> None:
    """Toggle HWND_TOPMOST / HWND_NOTOPMOST instantly without flicker."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        user32 = ctypes.windll.user32
        insert_after = ctypes.c_void_p(HWND_TOPMOST if topmost else HWND_NOTOPMOST)
        user32.SetWindowPos(
            ctypes.c_void_p(hwnd),
            insert_after,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )
    except Exception:
        pass
