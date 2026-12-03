# The database (storage/): player profiles, their settings, and every run
# saved while it's played.
#
# Run from the project root:
#     python -m unittest discover -v

import random
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from storage import TABLES, Database, RunRecorder
from ui import settings as settings_store
from ui.battle_screen import BattleScreen

PLAYER = {"name": "quarterly_report.docx", "class": "Mage", "hp": 90, "atk": 22, "speed": 45,
          "traits": ["document", "old"]}
ENEMIES = [
    {"name": "old_notes.txt", "class": "Mage", "hp": 30, "atk": 8, "speed": 30},
    {"name": "enemy_file.exe", "class": "Rogue", "hp": 34, "atk": 8, "speed": 35},
    {"name": "giant_backup.zip", "class": "Barbarian", "hp": 40, "atk": 9, "speed": 25, "boss": True},
]
LOOT = [{"name": "thesis_backup.docx", "role": "Heal", "description": "Restores 40% of max HP"},
        {"name": "settings.ini", "role": "Equipment", "description": "+3 ATK"}]


def play_out(screen, max_frames=60 * 600):
    """Let AUTO play the run to the end, answering prompts the simple way."""
    for _ in range(max_frames):
        screen.update(16)
        if screen.prompt:
            kind = screen.prompt["kind"]
            actions = [a for _, a, _ in screen.prompt["buttons"] if a]
            if kind in ("won", "lost"):
                return kind
            if screen.prompt.get("auto_ms"):
                continue
            pick = {"loot": "take", "low_hp": "auto_round", "recruit_chance": "try_recruit",
                    "folder": "leave_folder"}.get(kind)
            screen._prompt_action(pick if pick in actions else actions[0])
    raise AssertionError("the run never ended")


class DatabaseCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self._tmp.name) / "game.db")

    def tearDown(self):
        self.db.close()
        self._tmp.cleanup()

    def new_screen(self, recorder, seed=4):
        plan = {"enemies": [dict(e) for e in ENEMIES], "loot": [dict(i) for i in LOOT], "reserve": [], "folders": []}
        with patch("pygame.font.SysFont"):
            return BattleScreen(dict(PLAYER), plan=plan, rng=random.Random(seed), auto=True, recorder=recorder)

    def rows(self, sql, *params):
        return [dict(r) for r in self.db.conn.execute(sql, params)]


class TestProfiles(DatabaseCase):
    def test_every_table_is_created(self):
        names = {r["name"] for r in self.rows("SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.assertTrue(set(TABLES) <= names)

    def test_create_and_log_in(self):
        pid = self.db.create_player("  Ibrahim  ")
        player = self.db.log_in(pid)
        self.assertEqual(player["name"], "Ibrahim")
        self.assertEqual(player["role"], "player")
        self.assertIsNotNone(player["last_played_at"])

    def test_names_must_be_unique_and_not_guest(self):
        self.db.create_player("Jason")
        for bad in ("jason", "", "   ", "Guest"):
            with self.assertRaises(ValueError):
                self.db.create_player(bad)

    def test_most_recently_played_first(self):
        first, second = self.db.create_player("Evan"), self.db.create_player("Shermara")
        self.db.log_in(second)
        self.db.conn.execute("UPDATE player SET last_played_at = '2099-01-01T00:00:00' WHERE player_id = ?", (first,))
        self.assertEqual([p["name"] for p in self.db.players()], ["Evan", "Shermara"])

    def test_each_player_keeps_their_own_settings(self):
        a, b = self.db.create_player("A"), self.db.create_player("B")
        self.assertIsNone(self.db.load_settings(a))
        prefs = dict(settings_store.DEFAULTS, speed="faster", auto=True)
        self.db.save_settings(a, prefs)
        self.db.save_settings(b, settings_store.DEFAULTS)
        self.assertEqual(settings_store.clean(self.db.load_settings(a)), prefs)
        self.assertEqual(self.db.load_settings(b)["speed"], "normal")
        prefs["speech"] = "off"
        self.db.save_settings(a, prefs)  # saving again updates the same row
        self.assertEqual(self.db.load_settings(a)["speech"], "off")
        self.assertEqual(self.rows("SELECT COUNT(*) AS n FROM settings")[0]["n"], 2)

    def test_deleting_a_player_deletes_their_runs(self):
        pid = self.db.create_player("Temp")
        run_id = self.db.start_run(pid, "a.txt")
        self.db.start_battle(run_id, 1, ["b.exe"], False, False)
        self.db.delete_player(pid)
        self.assertEqual(self.db.counts()["run"], 0)
        self.assertEqual(self.db.counts()["battle"], 0)


class TestRunIsRecorded(DatabaseCase):
    def setUp(self):
        super().setUp()
        self.pid = self.db.create_player("Ibrahim")
        self.screen = self.new_screen(RunRecorder(self.db, self.pid))
        self.ending = play_out(self.screen)

    def test_run_row_matches_the_game(self):
        run = self.rows("SELECT * FROM run")[0]
        self.assertEqual(run["player_id"], self.pid)
        self.assertEqual(run["starting_file"], PLAYER["name"])
        self.assertEqual(run["status"], self.ending)
        self.assertEqual(run["gold"], self.screen.run.gold)
        self.assertIsNotNone(run["ended_at"])

    def test_every_battle_is_saved_with_its_outcome(self):
        battles = self.rows("SELECT * FROM battle ORDER BY battle_number")
        self.assertEqual(len(battles), self.screen.run.battle_number)
        self.assertTrue(all(b["outcome"] in ("won", "lost") for b in battles))
        won = [b for b in battles if b["outcome"] == "won"]
        self.assertEqual(self.rows("SELECT battles_won FROM run")[0]["battles_won"], len(won))
        # no folders in this run, so no gold was spent: every coin earned is still there
        self.assertEqual(sum(b["gold_won"] for b in battles), self.screen.run.gold)

    def test_battle_events_are_in_order_and_point_at_fighters(self):
        events = self.rows("SELECT * FROM battle_event ORDER BY battle_id, sequence_no")
        self.assertGreater(len(events), 5)
        for battle_id in {e["battle_id"] for e in events}:
            numbers = [e["sequence_no"] for e in events if e["battle_id"] == battle_id]
            self.assertEqual(numbers, list(range(1, len(numbers) + 1)))
        orphans = self.rows("""SELECT COUNT(*) AS n FROM battle_event e LEFT JOIN fighter f
                               ON f.fighter_id = e.actor_fighter_id WHERE f.fighter_id IS NULL""")
        self.assertEqual(orphans[0]["n"], 0)
        self.assertTrue(any(e["event_type"] == "knockout" for e in events))

    def test_recruit_rolls_match_the_engine(self):
        saved = self.rows("SELECT * FROM recruitment_check ORDER BY recruitment_check_id")
        checks = self.screen.run.recruitment_checks
        self.assertEqual(len(saved), len(checks))
        for row, check in zip(saved, checks):
            self.assertEqual((row["chance_pct"], row["roll_value"], bool(row["success"])),
                             (check.compatibility_pct, check.roll_value, check.success))

    def test_starting_fighter_is_on_the_roster(self):
        first = self.rows("""SELECT m.joined_how, s.file_name FROM roster_member m
                             JOIN fighter f ON f.fighter_id = m.fighter_id
                             JOIN file_scan s ON s.file_scan_id = f.file_scan_id
                             ORDER BY m.roster_member_id LIMIT 1""")[0]
        self.assertEqual(first, {"joined_how": "start", "file_name": PLAYER["name"]})
        still_on_team = self.rows("SELECT COUNT(*) AS n FROM roster_member WHERE left_battle IS NULL")[0]["n"]
        self.assertEqual(still_on_team, len(self.screen.run.team))

    def test_items_picked_up_are_saved(self):
        held = len(self.screen.run.inventory) + len(self.screen.run.equipped)
        slots = self.rows("SELECT * FROM inventory_slot")
        self.assertEqual(len([s for s in slots if not s["consumed"]]), held)

    def test_records_screen_queries(self):
        history = self.db.history(self.pid)
        self.assertEqual(len(history), 1)
        stats = self.db.stats(self.pid)
        self.assertEqual(stats["runs"], 1)
        self.assertEqual(stats["wins"], 1 if self.ending == "won" else 0)
        self.assertEqual(stats["recruit_tries"], len(self.screen.run.recruitment_checks))

    def test_deleting_the_player_removes_every_row_of_their_run(self):
        self.assertGreater(self.db.counts()["battle_event"], 0)
        self.db.delete_player(self.pid)
        self.assertTrue(all(n == 0 for n in self.db.counts().values()), self.db.counts())

    def test_only_file_names_are_stored_never_paths(self):
        names = [r["file_name"] for r in self.rows("SELECT file_name FROM file_scan")]
        self.assertTrue(names)
        self.assertFalse(any("/" in n or "\\" in n for n in names))


class TestQuitAndFailures(DatabaseCase):
    def test_leaving_mid_run_saves_it_as_quit(self):
        pid = self.db.create_player("Quitter")
        screen = self.new_screen(RunRecorder(self.db, pid))
        for _ in range(400):
            screen.update(16)
        screen.end_record()
        screen.end_record()  # twice is harmless
        self.assertEqual(self.rows("SELECT status FROM run")[0]["status"], "quit")
        self.assertEqual(self.rows("SELECT outcome FROM battle")[0]["outcome"], "quit")

    def test_guest_saves_nothing(self):
        play_out(self.new_screen(None))
        self.assertTrue(all(n == 0 for n in self.db.counts().values()))

    def test_a_broken_database_never_stops_the_game(self):
        pid = self.db.create_player("Unlucky")
        recorder = RunRecorder(self.db, pid)
        screen = self.new_screen(recorder)
        self.db.conn.close()  # the save file goes away mid-run
        with patch("builtins.print"):
            ending = play_out(screen)
        self.assertIn(ending, ("won", "lost"))
        self.assertIsNone(screen.recorder)
        self.db = Database(Path(self._tmp.name) / "game.db")  # for tearDown

    def test_database_file_survives_reopening(self):
        pid = self.db.create_player("Persistent")
        self.db.start_run(pid, "a.txt")
        self.db.close()
        self.db = Database(Path(self._tmp.name) / "game.db")
        self.assertEqual(self.db.players()[0]["runs"], 1)


class TestSettingsClean(unittest.TestCase):
    def test_bad_values_fall_back_to_defaults(self):
        cleaned = settings_store.clean({"speed": "warp", "speech": "some", "auto": True})
        self.assertEqual(cleaned["speed"], "normal")
        self.assertEqual(cleaned["speech"], "some")
        self.assertTrue(cleaned["auto"])
        self.assertEqual(settings_store.clean(None), settings_store.DEFAULTS)


if __name__ == "__main__":
    unittest.main()
