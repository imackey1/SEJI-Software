"""
session.py
----------
Everything desktop mode does to the real desktop, in one place, with a
promise: every icon goes back exactly where it was.

How that promise is kept:

- SNAPSHOT. Before the first icon moves, the position of EVERY desktop icon
  is recorded - in memory, in a recovery file, and in a dated backup.
- NAMES, NOT NUMBERS. Explorer numbers its icons, but the numbers change
  whenever a file appears or disappears on the desktop (a download, a
  OneDrive sync, a screenshot). So icons are tracked by their label and by
  where they were last seen; the session notices renumbering and re-finds
  each icon before moving it again.
- CHECKED PLACEMENT. Putting an icon back is verified by reading its position
  back. If Windows put it a few pixels off, it is corrected.
- SWEEP. When a fight ends, every icon is compared with the snapshot, and
  anything not where it started (even an icon the game never meant to move)
  is put back. Two icons with the same label are told apart by position.
- CRASH SAFETY. If the game dies mid-fight, the next launch (desktop OR
  window mode) reads the recovery file and does the same sweep.
  `python run_game.py --restore-icons` does it on demand, from the most
  recent backup.
"""

from __future__ import annotations

import json
import math
import tempfile
import time
from pathlib import Path
from typing import Optional

DATA_DIR = Path.home() / ".desktop_warfare"
RECOVERY_FILE = DATA_DIR / "moved_icons.json"
OLD_RECOVERY_FILE = Path(tempfile.gettempdir()) / "desktop_warfare_moved_icons.json"  # before v10
BACKUP_DIR = DATA_DIR / "layout_backups"
BACKUPS_KEPT = 5
CHECK_LABELS_EVERY = 1.0  # seconds: how often moved icons are re-identified mid-fight


def _distance(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _place(backend, index, x, y) -> bool:
    """Move an icon and check it landed there; correct once if Windows put it off. True if exact."""
    backend.set_position(index, x, y)
    rx, ry = backend.get_position(index)
    if (rx, ry) == (x, y):
        return True
    backend.set_position(index, 2 * x - rx, 2 * y - ry)  # aim off by the same error
    return tuple(backend.get_position(index)) == (x, y)


def _count(backend) -> int:
    return backend.count() if hasattr(backend, "count") else len(backend.items())


def _label(backend, index) -> Optional[str]:
    if hasattr(backend, "label"):
        return backend.label(index)
    labels = backend.items()
    return labels[index] if index < len(labels) else None


def sweep(backend, snapshot: list) -> int:
    """
    Put every icon back where the snapshot says it was. Icons are matched by
    label; when a label repeats, the icon already sitting on one of that
    label's spots keeps it, and the rest go to the nearest free spot.
    Icons not in the snapshot (files added since) are left alone.
    Returns how many icons were moved back.
    """
    labels = backend.items()
    moved = 0
    by_label: dict = {}
    for entry in snapshot:
        by_label.setdefault(entry["label"], []).append(tuple(entry["pos"]))
    for label, homes in by_label.items():
        icons = [i for i, l in enumerate(labels) if l == label]
        where = {i: tuple(backend.get_position(i)) for i in icons}
        free_homes = list(homes)
        out_of_place = []
        for i in icons:  # already home: stays
            if where[i] in free_homes:
                free_homes.remove(where[i])
            else:
                out_of_place.append(i)
        # The rest: each goes to the nearest spot still free (closest pairs first)
        pairs = sorted((_distance(where[i], h), i, h) for i in out_of_place for h in free_homes)
        done = set()
        for _, i, home in pairs:
            if i in done or home not in free_homes:
                continue
            _place(backend, i, *home)
            free_homes.remove(home)
            done.add(i)
            moved += 1
    return moved


class DesktopSession:
    def __init__(self, backend, recovery_file: Path = RECOVERY_FILE, backup_dir: Optional[Path] = None):
        self.backend = backend
        self.recovery_file = Path(recovery_file)
        self.backup_dir = Path(backup_dir) if backup_dir is not None else (
            BACKUP_DIR if self.recovery_file == RECOVERY_FILE else self.recovery_file.parent / "layout_backups")
        self.labels = backend.items()
        self.count = len(self.labels)
        self.moved = {}          # handle -> (label, home (x, y))
        self.icon_offsets = {}   # handle -> where the icon's center sits relative to the item position
        self.current = {}        # handle -> the icon's index in Explorer right now
        self.found = {}          # handle -> (label, position when found), for icons not moved yet
        self.last_sent = {}      # handle -> where we last put it
        self.snapshot = None     # every icon's (label, position) before the first move
        self.original_snap = None
        self.stopped = False     # set when the game is shutting down: no more moves
        self._checked_at = 0.0
        self.can_move = not backend.auto_arranged()

    # ------------------------------------------------------------ finding icons
    def find(self, fighter: dict) -> Optional[int]:
        """The desktop icon for this fighter (a handle the game keeps), or None if it isn't on the desktop."""
        meta = fighter.get("metadata")
        filename = getattr(meta, "filename", None) or fighter.get("name", "")
        display = getattr(meta, "name", None) or filename
        stem = filename.rsplit(".", 1)[0] if "." in filename.strip(".") else filename
        # Explorer may or may not show extensions, so try the exact name first.
        # A virtual icon (the Recycle Bin) isn't in any file, and its label is
        # translated on non-English Windows, so the scanner supplies that label.
        candidates = [filename, display, stem, fighter.get("desktop_label") or ""]
        self._sync()
        taken = {self.current.get(h, h) for h in self.moved}
        for candidate in candidates:
            if not candidate:
                continue
            matches = [i for i, label in enumerate(self.labels) if label.lower() == candidate.lower()]
            free = [i for i in matches if i not in taken]
            if free or matches:
                handle = (free or matches)[0]
                if handle not in self.moved:
                    self.found[handle] = (self.labels[handle], tuple(self.backend.get_position(handle)))
                    self.current[handle] = handle
                return handle
        return None

    def _index(self, handle) -> int:
        return self.current.get(handle, handle)

    # ------------------------------------------------------------ keeping track when Explorer renumbers
    def _sync(self, force: bool = False):
        """Notice if Explorer renumbered its icons, and re-find every icon we're holding."""
        try:
            count = _count(self.backend)
        except Exception:
            return
        stale = force or count != self.count
        now = time.monotonic()
        if not stale and self.moved and now - self._checked_at >= CHECK_LABELS_EVERY:
            self._checked_at = now
            stale = any(_label(self.backend, self._index(h)) != label for h, (label, _) in self.moved.items())
        if not stale:
            return
        self.labels = self.backend.items()
        self.count = len(self.labels)
        claimed = set()
        # Each icon we hold: the icon with its label closest to where we last saw it
        held = {h: (label, self.last_sent.get(h, home)) for h, (label, home) in self.moved.items()}
        for h, (label, pos) in self.found.items():
            held.setdefault(h, (label, pos))
        for handle, (label, seen_at) in sorted(held.items(), key=lambda kv: kv[0]):
            options = [i for i, l in enumerate(self.labels) if l == label and i not in claimed]
            if not options:
                continue  # the file is gone; the sweep will skip it too
            best = min(options, key=lambda i: _distance(self.backend.get_position(i), seen_at))
            self.current[handle] = best
            claimed.add(best)

    # ------------------------------------------------------------ moving icons
    def begin(self):
        """Called when a fight starts on the desktop."""
        self._take_snapshot()
        if self.original_snap is None:
            self.original_snap = self.backend.get_snap()
            if self.original_snap:
                self.backend.set_snap(False)  # let icons glide instead of jumping between grid cells
        self._save_recovery()

    def _take_snapshot(self):
        if self.snapshot is not None:
            return
        self.labels = self.backend.items()
        self.count = len(self.labels)
        self.snapshot = [{"label": label, "pos": list(self.backend.get_position(i))}
                         for i, label in enumerate(self.labels)]
        self._write_backup()

    def icon_center(self, handle):
        """Screen position of the middle of this icon's picture."""
        left, top, right, bottom = self.backend.icon_rect(self._index(handle))
        ox, oy = self.backend.client_origin()
        return ox + (left + right) / 2, oy + (top + bottom) / 2

    def icon_size(self, handle):
        left, top, right, bottom = self.backend.icon_rect(self._index(handle))
        return right - left, bottom - top

    def lift(self, handle):
        """Remember where an icon started before it's moved for the first time."""
        if handle in self.moved:
            return
        self._take_snapshot()
        self.found.pop(handle, None)
        index = self._index(handle)
        x, y = self.backend.get_position(index)
        self.moved[handle] = (self.labels[index], (x, y))
        self.current.setdefault(handle, index)
        cx, cy = self.icon_center(handle)
        ox, oy = self.backend.client_origin()
        self.icon_offsets[handle] = (cx - (ox + x), cy - (oy + y))
        self._save_recovery()

    def move_center_to(self, handle, screen_x, screen_y):
        """Move an icon so the middle of its picture lands at this screen point."""
        if not self.can_move or self.stopped:
            return
        self._sync()
        self.lift(handle)
        dx, dy = self.icon_offsets[handle]
        ox, oy = self.backend.client_origin()
        target = (round(screen_x - dx - ox), round(screen_y - dy - oy))
        if self.last_sent.get(handle) != target:
            self.backend.set_position(self._index(handle), *target)
            self.last_sent[handle] = target

    def reassert(self):
        """
        Re-send every fighting icon's position on its next move, even if it
        hasn't changed - so an icon someone dragged away by hand mid-fight
        snaps back into the arena instead of staying where it was dropped.
        """
        self.last_sent.clear()

    def put_back(self, handle):
        if handle not in self.moved:
            return
        self._sync()
        label, (x, y) = self.moved.pop(handle)
        index = self.current.pop(handle, handle)
        self.last_sent.pop(handle, None)
        self.icon_offsets.pop(handle, None)
        if self.can_move and _label(self.backend, index) == label:
            _place(self.backend, index, x, y)
        self._save_recovery()

    def restore_all(self) -> int:
        """
        Every icon goes home (checked against the snapshot of the whole
        desktop), and grid snapping comes back. Returns how many icons the
        final sweep had to fix beyond the ones it was tracking.
        """
        for handle in list(self.moved):
            self.put_back(handle)
        fixed = 0
        if self.snapshot is not None and self.can_move:
            fixed = sweep(self.backend, self.snapshot)
        if self.original_snap:
            self.backend.set_snap(True)
        self.original_snap = None
        self.snapshot = None
        self.current.clear()
        self.found.clear()
        self._clear_recovery()
        return fixed

    def stop(self):
        """The game is closing: stop moving icons, put everything back."""
        self.stopped = True
        self.restore_all()

    def close(self):
        self.restore_all()
        self.backend.close()

    # ------------------------------------------------------------ crash safety
    def _save_recovery(self):
        data = {"snap": bool(self.original_snap),
                "snapshot": self.snapshot or [],
                "icons": [{"label": label, "x": x, "y": y} for label, (x, y) in self.moved.values()]}
        try:
            self.recovery_file.parent.mkdir(parents=True, exist_ok=True)
            self.recovery_file.write_text(json.dumps(data), encoding="utf-8")
        except OSError:
            pass

    def _clear_recovery(self):
        for path in (self.recovery_file, OLD_RECOVERY_FILE if self.recovery_file == RECOVERY_FILE else None):
            if path is None:
                continue
            try:
                path.unlink()
            except OSError:
                pass

    def _write_backup(self):
        """A dated copy of the whole layout, kept for `run_game.py --restore-icons`."""
        try:
            self.backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            path = self.backup_dir / f"layout_{stamp}.json"
            path.write_text(json.dumps({"snapshot": self.snapshot}), encoding="utf-8")
            for old in sorted(self.backup_dir.glob("layout_*.json"))[:-BACKUPS_KEPT]:
                old.unlink()
        except OSError:
            pass


def recover_from_crash(backend, recovery_file: Path = RECOVERY_FILE) -> int:
    """
    If a previous run didn't get to put icons back, do it now.
    Returns how many icons were restored.
    """
    restored = 0
    files = [Path(recovery_file)]
    if Path(recovery_file) == RECOVERY_FILE:
        files.append(OLD_RECOVERY_FILE)  # left behind by an older version of the game
    for path in files:
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            path.unlink(missing_ok=True)
            continue
        if data.get("snapshot"):
            restored += sweep(backend, data["snapshot"])
        else:  # older format: only the moved icons, by label
            labels = backend.items()
            used = set()
            for icon in data.get("icons", []):
                for index, label in enumerate(labels):
                    if label == icon["label"] and index not in used:
                        _place(backend, index, icon["x"], icon["y"])
                        used.add(index)
                        restored += 1
                        break
        if data.get("snap"):
            backend.set_snap(True)
        path.unlink(missing_ok=True)
    return restored


def latest_backup(backup_dir: Path = BACKUP_DIR) -> Optional[Path]:
    backups = sorted(Path(backup_dir).glob("layout_*.json"))
    return backups[-1] if backups else None


def restore_from_backup(backend, path: Path) -> int:
    """Put every icon back to a saved layout (run_game.py --restore-icons)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return sweep(backend, data.get("snapshot", []))
