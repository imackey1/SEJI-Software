"""
fake.py
-------
A pretend desktop with the same methods as ExplorerDesktop, for tests and
for previewing desktop mode on Mac/Linux. Nothing real is touched.
"""

from __future__ import annotations

ICON = 48           # icon picture size, like Windows' "Medium icons"
CELL_W, CELL_H = 76, 86


class FakeDesktop:
    def __init__(self, labels, auto_arrange=False, origin=(0, 0), columns_from_top=8):
        self.labels = list(labels)
        self.auto = auto_arrange
        self.origin = origin
        self.snap = True
        self.moves = 0
        # Lay icons out in columns from the top-left, like a real desktop
        self.positions = [(12 + (i // columns_from_top) * CELL_W, 8 + (i % columns_from_top) * CELL_H)
                          for i in range(len(self.labels))]

    def items(self):
        return list(self.labels)

    def count(self):
        return len(self.labels)

    def label(self, index):
        return self.labels[index] if index < len(self.labels) else None

    def add_file(self, label, at=0, pos=(600, 600)):
        """A file appears on the desktop mid-fight: Explorer renumbers everything after it."""
        self.labels.insert(at, label)
        self.positions.insert(at, pos)

    def get_position(self, index):
        return self.positions[index]

    def set_position(self, index, x, y):
        if self.auto:
            return  # Explorer ignores moves when auto-arrange is on
        self.positions[index] = (int(x), int(y))
        self.moves += 1

    def icon_rect(self, index):
        x, y = self.positions[index]
        left = x + (CELL_W - ICON) // 2
        return left, y + 2, left + ICON, y + 2 + ICON

    def client_origin(self):
        return self.origin

    def auto_arranged(self):
        return self.auto

    def get_snap(self):
        return self.snap

    def set_snap(self, on):
        self.snap = on

    def close(self):
        pass
