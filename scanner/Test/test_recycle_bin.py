# The Recycle Bin lookup and the OneDrive safety rules.
# Run from the project root:
#     python -m unittest discover -v

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scanner import recycle_bin, windows_scanner
from scanner.file_attributes import (FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS, ONLINE_ONLY_FLAGS,
                                     online_only_attributes)


def fake_entry(filename, attributes, folder="C:/Users/me/Desktop"):
    """An os.DirEntry stand-in with Windows attribute bits, so tests run anywhere."""
    path = Path(folder) / filename

    class _Entry:
        name = filename

        def __init__(self):
            self.path = str(path)

        def stat(self):
            return SimpleNamespace(st_size=10, st_ctime=0.0, st_mtime=0.0,
                                   st_file_attributes=attributes)

        def is_dir(self):
            return False

    return _Entry()


class TestRecycleBinName(unittest.TestCase):
    def tearDown(self):
        recycle_bin._names_cache = None

    def test_there_is_always_a_label_to_look_for(self):
        names = recycle_bin.recycle_bin_names()
        self.assertIn("Recycle Bin", names)
        self.assertTrue(all(names))

    @unittest.skipIf(sys.platform == "win32", "Windows supplies a localized name")
    def test_off_windows_it_falls_back_to_the_english_name(self):
        self.assertEqual(recycle_bin.recycle_bin_names(), ("Recycle Bin",))

    def test_a_localized_shell_name_is_looked_up_first(self):
        with patch.object(recycle_bin, "_localized_name", return_value="Papperskorg"):
            recycle_bin._names_cache = None
            self.assertEqual(recycle_bin.recycle_bin_display_name(), "Papperskorg")
            self.assertIn("Recycle Bin", recycle_bin.recycle_bin_names())  # still a fallback

    def test_the_lookup_uses_the_shell_id_not_the_english_name(self):
        # FOLDERID_RecycleBinFolder is the same on every language of Windows.
        self.assertEqual(recycle_bin.RECYCLE_BIN_SHELL_PATH,
                         "::{645FF040-5081-101B-9F08-00AA002F954E}")

    def test_the_fighter_gets_the_label_and_icon_to_find(self):
        with patch.object(recycle_bin, "recycle_bin_names", return_value=("Papierkorb", "Recycle Bin")), \
             patch.object(recycle_bin, "recycle_bin_icon", return_value=Path("/cache/bin.png")):
            fields = recycle_bin.recycle_bin_fighter_fields()

        self.assertEqual(fields["desktop_label"], "Papierkorb")
        self.assertEqual(fields["icon_path"], Path("/cache/bin.png"))

    def test_no_icon_is_fine_the_ui_draws_its_stand_in(self):
        with patch.object(recycle_bin, "recycle_bin_icon", return_value=None):
            self.assertIsNone(recycle_bin.recycle_bin_fighter_fields()["icon_path"])


class TestOnlineOnlyFilesAreNeverDownloaded(unittest.TestCase):
    def test_every_cloud_placeholder_flag_counts(self):
        for flag in (0x1000, 0x40000, 0x400000):
            self.assertTrue(online_only_attributes(flag))

    def test_local_only_flags_are_not_online_only(self):
        # "Always keep on this device" (0x80000) and "Free up space" (0x100000)
        # are local-state flags, not downloads waiting to happen.
        self.assertFalse(online_only_attributes(0x00080000))
        self.assertFalse(online_only_attributes(0x00100000))
        self.assertFalse(online_only_attributes(0))

    def test_an_online_only_file_gets_no_icon_and_no_word_count(self):
        entry = fake_entry("cloud.docx", FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS)
        with patch.object(windows_scanner, "_find_icon") as find_icon, \
             patch.object(windows_scanner, "_count_words") as count_words:
            item = windows_scanner.read_item(entry)

        find_icon.assert_not_called()
        count_words.assert_not_called()
        self.assertTrue(item.is_online_only)
        self.assertIsNone(item.icon_path)
        self.assertEqual(item.word_count, 0)

    def test_find_icon_refuses_a_placeholder_before_asking_the_shell(self):
        with patch.object(windows_scanner, "is_online_only", return_value=True), \
             patch.object(windows_scanner, "shell_icon") as shell_icon:
            result = windows_scanner._find_icon(Path("C:/x/cloud.png"), ".png")

        self.assertIsNone(result)
        shell_icon.assert_not_called()


if __name__ == "__main__":
    unittest.main()
