import unittest
from types import SimpleNamespace

import pygame

from ui.icons import IconCache


class TestIcons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.font.init()  # the drawn stand-in icon renders its file extension

    def test_uses_the_ripped_icon_when_there_is_one(self):
        calls = []

        def loader(path, size):
            calls.append((path, size))
            return f"surface for {path}"

        icons = IconCache(loader)
        fighter = {"name": "photo.jpg", "class": "Barbarian",
                   "metadata": SimpleNamespace(icon_path="C:/cache/photo.png")}

        self.assertEqual(icons.get(fighter, 96), "surface for C:/cache/photo.png")
        self.assertEqual(calls, [("C:/cache/photo.png", (96, 96))])
        icons.get(fighter, 96)
        self.assertEqual(len(calls), 1)  # cached, not loaded again

    def test_a_fighter_with_its_own_icon_path_uses_it(self):
        # The Recycle Bin has no file behind it, so the scanner puts its real
        # icon straight on the fighter.
        bin_fighter = {"name": "Recycle Bin", "class": "Barbarian", "final": True,
                       "icon_path": "C:/cache/recycle_bin.png"}
        icons = IconCache(lambda path, size: f"surface for {path}")
        self.assertEqual(icons.get(bin_fighter, 96), "surface for C:/cache/recycle_bin.png")

    def test_falls_back_to_a_drawn_icon(self):
        def broken_loader(path, size):
            raise OSError("can't read that")

        icons = IconCache(broken_loader)
        with_bad_icon = {"name": "x.exe", "class": "Rogue", "metadata": SimpleNamespace(icon_path="x.ico")}
        without_icon = {"name": "notes.txt", "class": "Mage"}

        for fighter in (with_bad_icon, without_icon):
            surface = icons.get(fighter, 64)
            self.assertEqual(surface.get_size(), (64, 64))


if __name__ == "__main__":
    unittest.main()
