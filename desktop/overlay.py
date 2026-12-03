"""
overlay.py
----------
Turns the pygame window into a see-through layer over the whole screen.

Every pixel painted exactly KEY_COLOR becomes invisible, and clicks on it
go straight through to the desktop underneath. Everything else (HP bars,
speech bubbles, buttons) is drawn on top of your real desktop.

The fighters are your REAL desktop icons, and those live on the desktop
itself - underneath every open window. So for the length of a fight,
clear_view() minimizes the other windows (terminal, browser, Explorer...)
and restore_view() brings them back afterwards, exactly as they were.
"""

from __future__ import annotations

import os
import sys

import pygame

KEY_COLOR = (1, 1, 1)  # near-black, so text edges blend into a soft dark outline
WINDOW_SIZE = (900, 700)


def screen_size():
    """Size of the main monitor, in real pixels."""
    if sys.platform == "win32":
        import ctypes
        user32 = ctypes.windll.user32
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    info = pygame.display.Info()
    return info.current_w or 1280, info.current_h or 720


def _hwnd():
    return pygame.display.get_wm_info().get("window")


def enter():
    """Switch to the full-screen see-through overlay. Returns the new screen surface."""
    size = screen_size()
    os.environ["SDL_VIDEO_WINDOW_POS"] = "0,0"
    screen = pygame.display.set_mode(size, pygame.NOFRAME)
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_byte, wintypes.DWORD]
        user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, wintypes.UINT]
        hwnd = _hwnd()
        GWL_EXSTYLE, WS_EX_LAYERED, LWA_COLORKEY = -20, 0x00080000, 0x1
        HWND_TOPMOST, SWP_SHOWWINDOW = -1, 0x0040
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, user32.GetWindowLongW(hwnd, GWL_EXSTYLE) | WS_EX_LAYERED)
        r, g, b = KEY_COLOR
        user32.SetLayeredWindowAttributes(hwnd, r | (g << 8) | (b << 16), 0, LWA_COLORKEY)
        user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, size[0], size[1], SWP_SHOWWINDOW)
        user32.SetForegroundWindow(hwnd)
    pygame.display.set_caption("Desktop Warfare")
    return screen


def leave():
    """Back to the normal game window."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, wintypes.UINT]
        hwnd = _hwnd()
        GWL_EXSTYLE, WS_EX_LAYERED = -20, 0x00080000
        HWND_NOTOPMOST, SWP_NOMOVE, SWP_NOSIZE = -2, 0x0002, 0x0001
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & ~WS_EX_LAYERED)
        user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE)
    os.environ.pop("SDL_VIDEO_WINDOW_POS", None)
    os.environ["SDL_VIDEO_CENTERED"] = "1"
    screen = pygame.display.set_mode(WINDOW_SIZE)
    if sys.platform == "win32":
        import ctypes
        user32 = ctypes.windll.user32
        w, h = screen_size()
        user32.SetWindowPos(_hwnd(), 0, (w - WINDOW_SIZE[0]) // 2, (h - WINDOW_SIZE[1]) // 2, 0, 0, 0x0001)
    pygame.display.set_caption("Desktop Warfare")
    return screen


# ---------------------------------------------------------------------------
# Getting other windows out of the way during a fight
# ---------------------------------------------------------------------------

# Windows that are part of the desktop or taskbar themselves: never touched.
SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
                 "NotifyIconOverflowWindow", "Windows.UI.Core.CoreWindow", "SysListView32"}
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000


def should_minimize(window: dict) -> bool:
    """
    Whether a window would hide the fight. `window` = {"visible", "minimized",
    "own", "owner", "title", "class_name", "ex_style", "cloaked"}.
    Only ordinary, visible, top-level app windows count.
    """
    return (window.get("visible", False)
            and not window.get("minimized", False)
            and not window.get("own", False)
            and not window.get("owner")                       # dialogs belong to their app's window
            and not window.get("cloaked", False)              # hidden UWP / other-desktop windows
            and bool(window.get("title", "").strip())
            and window.get("class_name", "") not in SHELL_CLASSES
            and not window.get("ex_style", 0) & (WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE))


def clear_view() -> list:
    """
    Minimize every window that would cover the desktop, without stealing
    focus. Returns their handles (top first), for restore_view(). Windows only;
    elsewhere it does nothing.
    """
    if sys.platform != "win32":
        return []
    try:
        windows = _list_windows()
    except Exception as error:  # never let this stop a fight
        print(f"Couldn't tidy windows away ({error}); fighting anyway.")
        return []
    import ctypes
    user32 = ctypes.windll.user32
    SW_SHOWMINNOACTIVE = 7
    hidden = []
    for window in windows:
        if should_minimize(window):
            user32.ShowWindow(window["hwnd"], SW_SHOWMINNOACTIVE)
            hidden.append(window["hwnd"])
    return hidden


def restore_view(hidden: list):
    """Bring back the windows clear_view() minimized, in their old order, then the game window."""
    if sys.platform != "win32" or not hidden:
        return
    import ctypes
    user32 = ctypes.windll.user32
    SW_RESTORE = 9  # back to its old size - maximized windows come back maximized
    for hwnd in reversed(hidden):  # bottom first, so the old top window ends up on top
        if user32.IsWindow(hwnd) and user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
    own = _hwnd()
    if own:
        user32.SetForegroundWindow(own)


def _list_windows() -> list:
    """Every top-level window, top of the stack first, described for should_minimize()."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    dwmapi = ctypes.windll.dwmapi
    own = _hwnd()
    found = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetWindow.restype = wintypes.HWND
    GWL_EXSTYLE, GW_OWNER, DWMWA_CLOAKED = -20, 4, 14

    def describe(hwnd, _):
        title = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, title, 256)
        class_name = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, class_name, 256)
        cloaked = ctypes.c_int(0)
        dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        found.append({
            "hwnd": hwnd,
            "visible": bool(user32.IsWindowVisible(hwnd)),
            "minimized": bool(user32.IsIconic(hwnd)),
            "own": bool(own) and hwnd == own,
            "owner": bool(user32.GetWindow(hwnd, GW_OWNER)),
            "title": title.value,
            "class_name": class_name.value,
            "ex_style": user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF,
            "cloaked": bool(cloaked.value),
        })
        return True

    user32.EnumWindows(WNDENUMPROC(describe), 0)
    return found
