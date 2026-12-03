"""
desktop - fight on the real Windows desktop.

    python run_game.py          (desktop mode is the default; --window to opt out)

Every fighter's real desktop icon slides into the middle of your screen
and fights there; HP bars, speech bubbles and hit effects are drawn in a
see-through layer on top of your desktop. When the fight ends, every icon
goes back exactly where it was - checked against a snapshot of the whole
desktop, even if Windows renumbers its icons mid-fight, and even after a
crash or a closed console window (see session.py).

    python run_game.py --restore-icons     puts icons back to the layout
                                           saved before the most recent fight

If the icons can't be moved ("Auto arrange icons" is on, or this isn't
Windows), the fight still happens on the desktop, using copies of the icons.
"""

import atexit
import sys

from .explorer import DesktopUnavailable, ExplorerDesktop, make_dpi_aware
from .session import (OLD_RECOVERY_FILE, RECOVERY_FILE, DesktopSession, latest_backup, recover_from_crash,
                      restore_from_backup)


def open_session():
    """Connect to the real desktop, putting back any icons a crashed run left out of place."""
    backend = ExplorerDesktop()
    restored = recover_from_crash(backend)
    if restored:
        print(f"Put {restored} desktop icon(s) back where they were after the last run.")
    session = DesktopSession(backend)
    guard(session)
    return session


def recover_leftovers() -> int:
    """
    Window mode never moves icons, but a crashed desktop-mode run may have
    left some out. Put them back without starting desktop mode.
    """
    if not (RECOVERY_FILE.exists() or OLD_RECOVERY_FILE.exists()):
        return 0
    try:
        backend = ExplorerDesktop()
    except DesktopUnavailable:
        return 0
    try:
        restored = recover_from_crash(backend)
    finally:
        backend.close()
    if restored:
        print(f"Put {restored} desktop icon(s) back where they were after the last run.")
    return restored


def restore_icons() -> str:
    """`run_game.py --restore-icons`: back to the layout saved before the most recent fight."""
    try:
        backend = ExplorerDesktop()
    except DesktopUnavailable as reason:
        return f"Can't reach the desktop ({reason})."
    try:
        restored = recover_from_crash(backend)
        backup = latest_backup()
        if backup is not None:
            restored += restore_from_backup(backend, backup)
        elif not restored:
            return ("No saved layout yet. One is saved automatically before every desktop fight "
                    "(in your home folder, .desktop_warfare/layout_backups).")
    finally:
        backend.close()
    return f"Put {restored} desktop icon(s) back" + (f" to the layout saved in {backup.name}." if backup else ".")


_guards = []  # keeps the console handler alive while Windows may call it


def guard(session):
    """
    Put icons back however the game ends: normal exit, an error, Ctrl+C, the
    console window being closed, or Windows logging off / shutting down.
    """
    atexit.register(session.stop)
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        HANDLER = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)

        def on_console_event(event):
            # 0 Ctrl+C, 1 Ctrl+Break, 2 window closed, 5 log off, 6 shut down
            try:
                session.stop()
            except Exception:
                pass
            return False  # then let Windows close the program as usual

        handler = HANDLER(on_console_event)
        ctypes.windll.kernel32.SetConsoleCtrlHandler(handler, True)
        _guards.append(handler)
    except Exception:
        pass  # no console (e.g. started with pythonw): atexit still covers normal exits


__all__ = ["DesktopSession", "DesktopUnavailable", "ExplorerDesktop", "RECOVERY_FILE", "guard",
           "make_dpi_aware", "open_session", "recover_from_crash", "recover_leftovers", "restore_icons"]
