"""
explorer.py
-----------
Talks to the real Windows desktop: the icons you see on the desktop are
items in a list-view control (class "SysListView32") owned by Explorer.

This module can list those items, read where each one sits, and move
them. Reading an item's text or position means handing Explorer a memory
address, and that address has to live inside Explorer's own process, so
a small scratch buffer is allocated there (VirtualAllocEx) and copied
in and out (Read/WriteProcessMemory). Moving an item needs no files and
no admin rights; it's the same thing that happens when you drag an icon.

Windows only. Everything here raises DesktopUnavailable instead of
crashing when something isn't possible, so the game can fall back.
"""

from __future__ import annotations

import ctypes
import sys

try:
    from ctypes import wintypes
except (ImportError, ValueError):  # some Python builds can't import this off Windows
    wintypes = None


class DesktopUnavailable(Exception):
    """The real desktop can't be driven (not Windows, no access, etc.)."""


LVM_FIRST = 0x1000
LVM_GETITEMCOUNT = LVM_FIRST + 4
LVM_GETITEMRECT = LVM_FIRST + 14
LVM_GETITEMPOSITION = LVM_FIRST + 16
LVM_SETITEMPOSITION32 = LVM_FIRST + 49
LVM_SETEXTENDEDLISTVIEWSTYLE = LVM_FIRST + 54
LVM_GETEXTENDEDLISTVIEWSTYLE = LVM_FIRST + 55
LVM_GETITEMTEXTW = LVM_FIRST + 115
LVIF_TEXT = 0x0001
LVIR_ICON = 1
LVS_AUTOARRANGE = 0x0100
LVS_EX_SNAPTOGRID = 0x00080000
GWL_STYLE = -16

PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04

BUFFER_SIZE = 4096
ITEM_OFFSET = 0        # LVITEMW
POINT_OFFSET = 256     # POINT / RECT
TEXT_OFFSET = 512      # item text
TEXT_CHARS = 260


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class LVITEMW(ctypes.Structure):
    # Pointer fields are plain integers here: they hold addresses inside
    # Explorer's process, not ours.
    _fields_ = [("mask", ctypes.c_uint), ("iItem", ctypes.c_int), ("iSubItem", ctypes.c_int),
                ("state", ctypes.c_uint), ("stateMask", ctypes.c_uint), ("pszText", ctypes.c_void_p),
                ("cchTextMax", ctypes.c_int), ("iImage", ctypes.c_int), ("lParam", ctypes.c_void_p),
                ("iIndent", ctypes.c_int), ("iGroupId", ctypes.c_int), ("cColumns", ctypes.c_uint),
                ("puColumns", ctypes.c_void_p), ("piColFmt", ctypes.c_void_p), ("iGroup", ctypes.c_int)]


def _api():
    if sys.platform != "win32" or wintypes is None:
        raise DesktopUnavailable("desktop mode only works on Windows")

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HWND
    user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowExW.restype = wintypes.HWND
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SendMessageW.restype = ctypes.c_ssize_t
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(POINT)]

    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.VirtualAllocEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t,
                                        wintypes.DWORD, wintypes.DWORD]
    kernel32.VirtualAllocEx.restype = ctypes.c_void_p
    kernel32.VirtualFreeEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD]
    kernel32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                           ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    kernel32.WriteProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                            ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    kernel32.IsWow64Process.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    return user32, kernel32


def _find_desktop_listview(user32):
    """Explorer's desktop list view. Usually under Progman; sometimes moved under a WorkerW."""
    progman = user32.FindWindowW("Progman", None)
    defview = user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None) if progman else None

    if not defview:  # e.g. while a wallpaper slideshow is running
        found = []
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def check(hwnd, _):
            view = user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None)
            if view:
                found.append(view)
                return False
            return True

        user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
        callback = WNDENUMPROC(check)  # keep a reference while Windows calls it
        user32.EnumWindows(callback, 0)
        defview = found[0] if found else None

    listview = user32.FindWindowExW(defview, None, "SysListView32", None) if defview else None
    if not listview:
        raise DesktopUnavailable("couldn't find the desktop icons (is Explorer running?)")
    return listview


class ExplorerDesktop:
    """The real desktop's icons."""

    def __init__(self):
        self.user32, self.kernel32 = _api()
        k = self.kernel32

        # 32-bit Python can't hand addresses to 64-bit Explorer.
        is_wow64 = wintypes.BOOL()
        k.IsWow64Process(k.GetCurrentProcess(), ctypes.byref(is_wow64))
        if ctypes.sizeof(ctypes.c_void_p) == 4 and is_wow64.value:
            raise DesktopUnavailable("desktop mode needs 64-bit Python on 64-bit Windows")

        self.listview = _find_desktop_listview(self.user32)
        pid = wintypes.DWORD()
        self.user32.GetWindowThreadProcessId(self.listview, ctypes.byref(pid))
        self.process = k.OpenProcess(PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE
                                     | PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not self.process:
            raise DesktopUnavailable("Windows didn't allow access to the desktop icons")
        self.buffer = k.VirtualAllocEx(self.process, None, BUFFER_SIZE, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
        if not self.buffer:
            k.CloseHandle(self.process)
            raise DesktopUnavailable("couldn't reserve memory for talking to Explorer")

    # -- low-level helpers
    def _send(self, message, wparam=0, lparam=0):
        return self.user32.SendMessageW(self.listview, message, wparam, lparam)

    def _write(self, offset, struct):
        self.kernel32.WriteProcessMemory(self.process, self.buffer + offset, ctypes.byref(struct),
                                         ctypes.sizeof(struct), None)

    def _read(self, offset, struct):
        self.kernel32.ReadProcessMemory(self.process, self.buffer + offset, ctypes.byref(struct),
                                        ctypes.sizeof(struct), None)
        return struct

    # -- what the game uses
    def items(self) -> list[str]:
        """The label of every desktop icon, in Explorer's order (the index is the icon's id)."""
        return [self.label(index) for index in range(self.count())]

    def count(self) -> int:
        """How many icons are on the desktop (cheap: one message, no text)."""
        return self._send(LVM_GETITEMCOUNT)

    def label(self, index) -> str:
        """One icon's label."""
        item = LVITEMW(mask=LVIF_TEXT, iItem=index, iSubItem=0,
                       pszText=self.buffer + TEXT_OFFSET, cchTextMax=TEXT_CHARS)
        self._write(ITEM_OFFSET, item)
        length = self._send(LVM_GETITEMTEXTW, index, self.buffer + ITEM_OFFSET)
        text = (ctypes.c_wchar * TEXT_CHARS)()
        self._read(TEXT_OFFSET, text)
        return text.value[:max(0, length)] if length > 0 else text.value

    def get_position(self, index):
        self._send(LVM_GETITEMPOSITION, index, self.buffer + POINT_OFFSET)
        p = self._read(POINT_OFFSET, POINT())
        return p.x, p.y

    def set_position(self, index, x, y):
        self._write(POINT_OFFSET, POINT(int(x), int(y)))
        self._send(LVM_SETITEMPOSITION32, index, self.buffer + POINT_OFFSET)

    def icon_rect(self, index):
        """(left, top, right, bottom) of the icon picture itself, in list-view coordinates."""
        self._write(POINT_OFFSET, RECT(LVIR_ICON, 0, 0, 0))
        self._send(LVM_GETITEMRECT, index, self.buffer + POINT_OFFSET)
        r = self._read(POINT_OFFSET, RECT())
        return r.left, r.top, r.right, r.bottom

    def client_origin(self):
        """Screen position of the list view's (0, 0)."""
        p = POINT(0, 0)
        self.user32.ClientToScreen(self.listview, ctypes.byref(p))
        return p.x, p.y

    def auto_arranged(self) -> bool:
        """With "Auto arrange icons" on, Explorer refuses to let icons move."""
        return bool(self.user32.GetWindowLongW(self.listview, GWL_STYLE) & LVS_AUTOARRANGE)

    def get_snap(self) -> bool:
        return bool(self._send(LVM_GETEXTENDEDLISTVIEWSTYLE) & LVS_EX_SNAPTOGRID)

    def set_snap(self, on: bool):
        """"Align icons to grid". Turned off during a fight so icons can glide, then restored."""
        self._send(LVM_SETEXTENDEDLISTVIEWSTYLE, LVS_EX_SNAPTOGRID, LVS_EX_SNAPTOGRID if on else 0)

    def close(self):
        if self.buffer:
            self.kernel32.VirtualFreeEx(self.process, self.buffer, 0, MEM_RELEASE)
            self.buffer = None
        if self.process:
            self.kernel32.CloseHandle(self.process)
            self.process = None


def make_dpi_aware():
    """
    Without this, Windows scales our coordinates on high-DPI screens and the
    overlay wouldn't line up with the real icons. Call before opening a window.
    """
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
