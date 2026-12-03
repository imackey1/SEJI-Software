# Run from the project root:
#     python -m unittest discover -v

import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scanner.shell_icons import bgra_to_image, shell_icon
from scanner.windows_scanner import scan_folder


class TestShellIconPixels(unittest.TestCase):
    def test_photo_thumbnail_with_no_alpha_becomes_opaque(self):
        # A photo thumbnail comes back with every alpha byte = 0
        blue_green_red_alpha = bytes([10, 20, 200, 0]) * 4
        image = bgra_to_image(blue_green_red_alpha, 2, 2)
        self.assertEqual(image.getpixel((0, 0)), (200, 20, 10, 255))

    def test_premultiplied_icon_edges_keep_their_color(self):
        # Half-transparent pure red, premultiplied: stored as red=128, alpha=128
        image = bgra_to_image(bytes([0, 0, 128, 128, 0, 0, 255, 255]), 2, 1)
        red, green, blue, alpha = image.getpixel((0, 0))
        self.assertEqual(alpha, 128)
        self.assertGreater(red, 240)  # un-premultiplied back to full red
        self.assertEqual(image.getpixel((1, 0)), (255, 0, 0, 255))


class TestScannerUsesRealImages(unittest.TestCase):
    @unittest.skipIf(sys.platform == "win32", "on Windows the shell thumbnail is used instead")
    def test_shell_icon_is_windows_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "notes.txt"
            file.write_text("hi")
            self.assertIsNone(shell_icon(file))

    def test_a_picture_gets_an_icon(self):
        with tempfile.TemporaryDirectory() as tmp:
            photo = Path(tmp) / "photo.png"
            Image.new("RGB", (40, 30), (200, 80, 40)).save(photo)

            items = scan_folder(Path(tmp))

            self.assertIsNotNone(items[0].icon_path)
            with Image.open(items[0].icon_path) as icon:
                self.assertGreater(icon.width, 0)


if __name__ == "__main__":
    unittest.main()
