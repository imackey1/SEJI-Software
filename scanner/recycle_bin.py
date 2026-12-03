"""
recycle_bin.py
--------------
Finds the Recycle Bin the way Explorer does: by its shell identity, never by
its English name.

The Recycle Bin is not a file in the Desktop folder. It is a virtual shell
item that Explorer draws on the desktop, so scanning the Desktop folder never
sees it - and its label is translated on non-English Windows ("Papperskorg",
"Corbeille", "Papierkorb", "Корзина", ...). Its `FOLDERID_RecycleBinFolder`
id, however, is the same on every language of Windows.

This module asks Windows for:
  * its display name in the user's own language, through
    SHGetFileInfoW(SHGFI_DISPLAYNAME) on that shell path;
  * the exact picture Explorer shows for it, through
    scanner.shell_icons.shell_icon (same IShellItemImageFactory call as any
    other icon).

The English name is kept only as a last-resort fallback, so a lookup still
has something to try if the shell can't answer.

Windows only. Everywhere else the name falls back to "Recycle Bin" and the
icon is None, so the UI draws its stand-in bin. Read-only: nothing is opened,
downloaded, or changed.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

# The English label, kept as a fallback and for tests. Never the primary key.
RECYCLE_BIN_NAME = "Recycle Bin"

# FOLDERID_RecycleBinFolder: Windows' own id for the bin, identical in every language.
RECYCLE_BIN_FOLDER_ID = "{645FF040-5081-101B-9F08-00AA002F954E}"
# A shell parsing name ("::{GUID}"); it is not a path on disk and can't be stat'ed.
RECYCLE_BIN_SHELL_PATH = "::" + RECYCLE_BIN_FOLDER_ID

MAX_NAME_CHARS = 260

_names_cache: Optional[tuple[str, ...]] = None


def recycle_bin_names() -> tuple[str, ...]:
    """
    Every label the Recycle Bin's desktop icon can have on this PC, best first.
    Never empty: the localized name if Windows gives one, then "Recycle Bin".
    """
    global _names_cache
    if _names_cache is None:
        names = []
        for name in (_localized_name(), RECYCLE_BIN_NAME):
            if name and name not in names:
                names.append(name)
        _names_cache = tuple(names)
    return _names_cache


def recycle_bin_display_name() -> str:
    """The name Explorer shows for the bin here (e.g. "Papperskorg")."""
    return recycle_bin_names()[0]


def _localized_name() -> Optional[str]:
    """The bin's display name in the current Windows UI language, or None."""
    if sys.platform != "win32":
        return None

    import ctypes
    from ctypes import wintypes

    class SHFILEINFOW(ctypes.Structure):
        _fields_ = [
            ("hIcon", wintypes.HICON),
            ("iIcon", ctypes.c_int),
            ("dwAttributes", wintypes.DWORD),
            ("szDisplayName", wintypes.WCHAR * MAX_NAME_CHARS),
            ("szTypeName", wintypes.WCHAR * 80),
        ]

    SHGFI_DISPLAYNAME = 0x000000200

    try:
        shell32 = ctypes.WinDLL("shell32")
        shell32.SHGetFileInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                           ctypes.POINTER(SHFILEINFOW),
                                           wintypes.UINT, wintypes.UINT]
        shell32.SHGetFileInfoW.restype = ctypes.c_void_p
        info = SHFILEINFOW()
        if not shell32.SHGetFileInfoW(RECYCLE_BIN_SHELL_PATH, 0, ctypes.byref(info),
                                      ctypes.sizeof(info), SHGFI_DISPLAYNAME):
            return None
        return info.szDisplayName or None
    except (OSError, AttributeError):  # not Windows after all, or no shell
        return None


def recycle_bin_icon() -> Optional[Path]:
    """PNG of the real Recycle Bin icon, or None if it can't be had."""
    from .shell_icons import shell_icon

    # A shell namespace name, not a file: shell_icon handles that case.
    return shell_icon(RECYCLE_BIN_SHELL_PATH)


def recycle_bin_fighter_fields() -> dict:
    """
    The extra keys the Recycle Bin fighter needs so the game can find its real
    desktop icon on any language of Windows and draw its real icon in the
    window: `desktop_label` (the localized label to match) and `icon_path`.

    icon_path is None when the icon isn't available (not Windows, or the shell
    refused); the UI then falls back to its drawn bin.
    """
    return {
        "desktop_label": recycle_bin_display_name(),
        "icon_path": recycle_bin_icon(),
    }
