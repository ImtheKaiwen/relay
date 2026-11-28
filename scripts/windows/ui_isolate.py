"""Keep a person's mouse and keyboard away from the TEST window during a packaged probe.

The window is disabled (Windows delivers it no input; the probe's input goes through the debug
protocol, not through Windows) and taken off the taskbar so it cannot be clicked back or
minimised from there. Only the process under test is touched.
"""

from __future__ import annotations

import ctypes

_GWL_EXSTYLE = -20
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_APPWINDOW = 0x00040000


def isolate(hwnd: int) -> bool:
    user32 = ctypes.windll.user32
    style = user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
    user32.ShowWindow(hwnd, 0)  # hide, so the taskbar notices the style change
    user32.SetWindowLongW(hwnd, _GWL_EXSTYLE, (style | _WS_EX_TOOLWINDOW) & ~_WS_EX_APPWINDOW)
    user32.ShowWindow(hwnd, 8)  # show without taking focus
    user32.EnableWindow(hwnd, False)
    return not user32.IsWindowEnabled(hwnd)
