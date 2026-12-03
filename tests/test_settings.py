# The SETTINGS screen's saved choices (ui/settings.py).
#
# Run from the project root:
#     python -m unittest discover -v

import tempfile
import unittest
from pathlib import Path

from ui import settings


class TestSettings(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "settings.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_defaults_when_nothing_is_saved(self):
        self.assertEqual(settings.load(self.path), settings.DEFAULTS)
        self.assertEqual(settings.DEFAULTS["play_on"], "desktop")
        self.assertTrue(settings.DEFAULTS["hide_windows"])

    def test_choices_are_saved_and_come_back(self):
        prefs = settings.load(self.path)
        settings.cycle(prefs, "speed")     # normal -> fast
        settings.cycle(prefs, "speech")    # lots -> some
        self.assertTrue(settings.save(prefs, self.path))
        again = settings.load(self.path)
        self.assertEqual((again["speed"], again["speech"]), ("fast", "some"))
        self.assertEqual(settings.label(again, "speed"), "Fast")

    def test_cycling_wraps_around(self):
        prefs = dict(settings.DEFAULTS)
        for _ in range(3):
            settings.cycle(prefs, "speech")
        self.assertEqual(prefs["speech"], "lots")

    def test_a_broken_or_odd_file_falls_back_to_defaults(self):
        self.path.write_text("{not json")
        self.assertEqual(settings.load(self.path), settings.DEFAULTS)
        self.path.write_text('{"speed": "warp", "speech": "off"}')
        prefs = settings.load(self.path)
        self.assertEqual((prefs["speed"], prefs["speech"]), ("normal", "off"))


if __name__ == "__main__":
    unittest.main()
