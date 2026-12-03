"""
shell_icons.py
--------------
Rips the exact picture Windows Explorer shows for a file: the real photo
thumbnail for pictures, a frame for videos, the page preview or app icon for
documents, the program's own icon for .exe and shortcuts.

It asks the Windows shell for it (IShellItemImageFactory, the same API
Explorer uses), saves it as a PNG in the icon cache, and returns the path.
Read-only: it never opens, changes, or moves the file itself.

Windows only. Everywhere else shell_icon() returns None and the scanner
falls back to its other methods (image files show themselves, .exe icons
come from icoextract).
"""

from __future__ import annotations

import hashlib
import sys
import tempfile
from pathlib import Path
from typing import Optional, Union

from .file_attributes import is_online_only

ICON_CACHE_DIR = Path(tempfile.gettempdir()) / "desktop_warfare_icons"  # same folder windows_scanner uses
SHELL_ICON_SIZE = 256  # ask for Explorer's biggest ("jumbo") version; the UI scales it down

# IShellItemImageFactory::GetImage flags
SIIGBF_RESIZETOFIT = 0x00
SIIGBF_BIGGERSIZEOK = 0x01

_com_ready = False


def _is_shell_namespace(target) -> bool:
    """A "::{GUID}" / "shell:..." name, like the Recycle Bin's: not a path on disk."""
    return isinstance(target, str) and (target.startswith("::") or target.startswith("shell:"))


def _cache_key(target, size: int) -> str:
    text = str(target).lower()
    if _is_shell_namespace(target):  # nothing to stat; the shell name is the identity
        return f"shell|{size}|{text}"
    stat = Path(target).stat()
    return f"shell|{size}|{text}|{stat.st_mtime_ns}|{stat.st_size}"


def shell_icon(target: Union[str, Path], size: int = SHELL_ICON_SIZE) -> Optional[Path]:
    """
    PNG of what Explorer shows for `target`, or None if it can't be had.

    `target` is normally a file or folder path. It can also be a shell
    namespace name such as the Recycle Bin's "::{645FF040-...}", which isn't
    on disk and so can't be stat'ed.

    Online-only OneDrive files are refused: asking the shell to thumbnail one
    makes Windows download it, and a scan must never do that.
    """
    if sys.platform != "win32":
        return None
    try:
        if not _is_shell_namespace(target) and is_online_only(target):
            return None

        key = _cache_key(target, size)
        cached = ICON_CACHE_DIR / (hashlib.sha1(key.encode("utf-8")).hexdigest() + ".png")
        if cached.exists():
            return cached

        image = _windows_shell_image(str(target), size)
        if image is None:
            return None
        ICON_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        image.save(cached)
        return cached
    except Exception:  # missing file, COM failure, odd bitmap - just fall back
        return None


def bgra_to_image(data: bytes, width: int, height: int):
    """
    Turn the shell's 32-bit top-down BGRA pixels into a Pillow RGBA image.

    The shell hands back premultiplied alpha for icons, and an all-zero
    alpha channel for plain thumbnails (photos), which would otherwise come
    out completely invisible.
    """
    from PIL import Image

    image = Image.frombuffer("RGBA", (width, height), bytes(data), "raw", "BGRA", 0, 1)
    alpha_min, alpha_max = image.getchannel("A").getextrema()
    if alpha_max == 0:          # no alpha at all: an opaque thumbnail
        image.putalpha(255)
        return image
    if alpha_min == 255:        # fully opaque already
        return image
    # Undo premultiplication so semi-transparent edges keep their real color.
    return Image.frombytes("RGBa", image.size, image.tobytes()).convert("RGBA")


def _windows_shell_image(parsing_name: str, size: int):
    import ctypes
    from ctypes import wintypes

    global _com_ready

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                    ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

    class SIZE(ctypes.Structure):
        _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]

    class BITMAP(ctypes.Structure):
        _fields_ = [("bmType", ctypes.c_long), ("bmWidth", ctypes.c_long), ("bmHeight", ctypes.c_long),
                    ("bmWidthBytes", ctypes.c_long), ("bmPlanes", wintypes.WORD),
                    ("bmBitsPixel", wintypes.WORD), ("bmBits", ctypes.c_void_p)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                    ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long),
                    ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]

    ole32 = ctypes.WinDLL("ole32")
    shell32 = ctypes.WinDLL("shell32")
    gdi32 = ctypes.WinDLL("gdi32")
    user32 = ctypes.WinDLL("user32")

    # Handles are pointer-sized; without argtypes, 64-bit Python truncates them.
    shell32.SHCreateItemFromParsingName.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p,
                                                    ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
    shell32.SHCreateItemFromParsingName.restype = ctypes.c_long
    ole32.CLSIDFromString.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(GUID)]
    gdi32.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p]
    gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                ctypes.c_void_p, ctypes.POINTER(BITMAPINFO), wintypes.UINT]
    gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]

    if not _com_ready:
        ole32.CoInitializeEx(None, 0x2)  # apartment-threaded; harmless if already initialized
        _com_ready = True

    iid = GUID()
    ole32.CLSIDFromString("{bcc18b79-ba16-442f-80c4-8a59c30c463b}", ctypes.byref(iid))  # IShellItemImageFactory
    factory = ctypes.c_void_p()
    if shell32.SHCreateItemFromParsingName(parsing_name, None, ctypes.byref(iid), ctypes.byref(factory)) != 0:
        return None

    # COM call through the vtable: 0 QueryInterface, 1 AddRef, 2 Release, 3 GetImage
    vtable = ctypes.cast(factory, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    get_image = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, SIZE, ctypes.c_int,
                                   ctypes.POINTER(wintypes.HBITMAP))(vtable[3])
    release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtable[2])

    hbitmap = wintypes.HBITMAP()
    try:
        if get_image(factory, SIZE(size, size), SIIGBF_RESIZETOFIT | SIIGBF_BIGGERSIZEOK,
                     ctypes.byref(hbitmap)) != 0 or not hbitmap:
            return None
    finally:
        release(factory)

    try:
        bm = BITMAP()
        gdi32.GetObjectW(hbitmap, ctypes.sizeof(BITMAP), ctypes.byref(bm))
        width, height = bm.bmWidth, abs(bm.bmHeight)
        if width <= 0 or height <= 0:
            return None

        info = BITMAPINFO()
        info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        info.bmiHeader.biWidth = width
        info.bmiHeader.biHeight = -height  # negative = rows top to bottom
        info.bmiHeader.biPlanes = 1
        info.bmiHeader.biBitCount = 32
        info.bmiHeader.biCompression = 0  # BI_RGB

        pixels = (ctypes.c_ubyte * (width * height * 4))()
        screen_dc = user32.GetDC(None)
        try:
            rows = gdi32.GetDIBits(screen_dc, hbitmap, 0, height, pixels, ctypes.byref(info), 0)
        finally:
            user32.ReleaseDC(None, screen_dc)
        if rows != height:
            return None
        return bgra_to_image(bytes(pixels), width, height)
    finally:
        gdi32.DeleteObject(hbitmap)
