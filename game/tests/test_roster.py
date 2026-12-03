# End-to-end check that every module connects:
# scanner -> classes_loot_equipment -> stats -> nlg -> the dicts the UI draws.
#
# Run from the project root:
#     python -m unittest discover -v

import random
import tempfile
import unittest
from pathlib import Path

import nlg
from game import base_stats, build_roster, choose_lineup, make_dialogue_provider, pick_enemy, plan_run
from game.stats import BASE_STATS, STAT_VARIATION
from classes_loot_equipment import FighterClass
from scanner import scan_folder

UI_KEYS = {"name", "class", "hp", "atk", "speed", "description", "traits", "metadata"}
VALID_CLASSES = {"Barbarian", "Mage", "Rogue"}


class TestPipeline(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        folder = Path(self._tmp.name)
        (folder / "novel.txt").write_text("word " * 4000)
        (folder / "short_note.txt").write_text("hi")
        (folder / "movie.mp4").write_bytes(b"\0" * 300_000)
        (folder / "logo.ico").write_bytes(b"\0" * 100)
        (folder / "settings.ini").write_text("[a]")
        (folder / "cleanup.bat").write_text("echo hi")
        (folder / "Old Stuff").mkdir()
        work = folder / "Work"
        work.mkdir()
        (work / "deck.pptx").write_bytes(b"\0" * 50_000)
        (work / "mockup.png").write_bytes(b"\0" * 20_000)
        (work / "deploy.ps1").write_text("echo deploy")
        (work / "tweaks.ini").write_text("[x]")
        (work / "junk.tmp").write_text("x")
        self.items = scan_folder(folder, extract_icons=False)
        self.roster = build_roster(self.items)

    def tearDown(self):
        self._tmp.cleanup()

    def test_fighters_and_items_are_split(self):
        fighter_names = {f.item.filename for f in self.roster.fighters}
        item_names = {r.record.filename for r in self.roster.items}
        self.assertEqual(fighter_names, {"novel.txt", "short_note.txt", "movie.mp4", "logo.ico"})
        self.assertEqual(item_names, {"settings.ini", "cleanup.bat"})

    def test_ui_dicts_have_everything_the_ui_reads(self):
        for fighter in self.roster.fighters:
            data = fighter.to_ui_dict()
            self.assertEqual(set(data), UI_KEYS)
            self.assertIn(data["class"], VALID_CLASSES)
            self.assertGreater(data["hp"], 0)

    def test_lineup_offers_one_of_each_class_when_possible(self):
        lineup = choose_lineup(self.roster.fighters)
        self.assertEqual(len(lineup), 3)
        self.assertEqual({f.fighter_class for f in lineup}, set(FighterClass))

    def test_random_lineup_changes_but_keeps_one_of_each_class(self):
        rng = random.Random(7)
        seen = set()
        for _ in range(30):
            lineup = choose_lineup(self.roster.fighters, rng=rng)
            self.assertEqual(len(lineup), 3)
            self.assertEqual(len({id(f) for f in lineup}), 3)  # no file twice
            self.assertEqual({f.fighter_class for f in lineup}, set(FighterClass))
            seen.add(tuple(f.item.name for f in lineup))
        self.assertGreater(len(seen), 1)  # not the same three every time

    def test_enemy_is_never_the_players_own_file(self):
        player = self.roster.fighters[0].to_ui_dict()
        rng = random.Random(1)
        for _ in range(50):
            enemy = pick_enemy(self.roster.fighters, player, rng)
            self.assertNotEqual(enemy["metadata"].path, player["metadata"].path)

    def test_dialogue_provider_answers_every_battle_situation(self):
        provide = make_dialogue_provider()
        fighter = self.roster.fighters[0].to_ui_dict()
        for situation in (nlg.situations.ENEMY_INTRO, nlg.situations.INTRO, nlg.situations.ATTACK,
                          nlg.situations.DAMAGE, nlg.situations.LOW_HEALTH, nlg.situations.DODGE,
                          nlg.situations.VICTORY, nlg.situations.DEFEAT):
            with self.subTest(situation=situation):
                line = provide(situation, fighter)
                self.assertIsInstance(line, str)
                self.assertTrue(line.strip())

    def test_dialogue_provider_doesnt_repeat_a_fighters_last_lines(self):
        provide = make_dialogue_provider()
        # A huge Barbarian has just ONE class+trait "damage" line in the NLG
        fighter = {"name": "huge.mp4", "class": "Barbarian",
                   "metadata": {"name": "huge.mp4", "extension": ".mp4", "size_bytes": 200_000_000}}
        lines = [provide(nlg.situations.DAMAGE, fighter) for _ in range(12)]
        for i in range(1, len(lines)):
            self.assertNotIn(lines[i], lines[max(0, i - 2):i])
        self.assertGreaterEqual(len(set(lines)), 3)

    def test_dialogue_provider_handles_demo_dicts_without_metadata(self):
        provide = make_dialogue_provider()
        line = provide(nlg.situations.ENEMY_INTRO, {"name": "enemy_file.exe", "class": "Rogue"})
        self.assertTrue(line.strip())


class TestRunPlan(unittest.TestCase):
    def setUp(self):
        TestPipeline.setUp(self)

    def tearDown(self):
        self._tmp.cleanup()

    def test_folders_are_found_and_their_files_live_there(self):
        names = {f.item.filename for f in self.roster.folders}
        self.assertEqual(names, {"Old Stuff", "Work"})
        plan = plan_run(self.roster, self.roster.fighters[0].to_ui_dict(), random.Random(1))
        work = next(f for f in plan["folders"] if f["name"] == "Work")
        kinds = {r["data"]["name"]: r["kind"] for r in work["residents"]}
        # Item files are for sale (never junk); fighter files teach or are for hire
        self.assertEqual(kinds["deploy.ps1"], "shop")
        self.assertEqual(kinds["tweaks.ini"], "shop")
        self.assertNotIn("junk.tmp", kinds)
        self.assertEqual({kinds["deck.pptx"], kinds["mockup.png"]}, {"teacher", "hire"})
        # Folder files never show up as enemies
        enemy_names = {e["name"] for e in plan["enemies"] + plan["reserve"]}
        self.assertFalse(enemy_names & set(kinds))

    def test_an_empty_folder_still_has_someone_home(self):
        plan = plan_run(self.roster, self.roster.fighters[0].to_ui_dict(), random.Random(1))
        old = next(f for f in plan["folders"] if f["name"] == "Old Stuff")
        self.assert_worth_a_visit(old)

    def assert_worth_a_visit(self, folder):
        kinds = [r["kind"] for r in folder["residents"]]
        self.assertIn("teacher", kinds)
        self.assertIn("hire", kinds)
        self.assertGreaterEqual(kinds.count("shop"), 2)
        self.assertIn("Heal", [r["data"].get("role") for r in folder["residents"]])

    def test_every_folder_has_a_heal_items_a_teacher_and_a_hire(self):
        plan = plan_run(self.roster, self.roster.fighters[0].to_ui_dict(), random.Random(1))
        for folder in plan["folders"]:
            with self.subTest(folder=folder["name"]):
                self.assert_worth_a_visit(folder)
                self.assertLessEqual(len(folder["residents"]), 7)

    def test_nine_battles_with_bosses_and_the_recycle_bin_last(self):
        player = self.roster.fighters[0].to_ui_dict()
        plan = plan_run(self.roster, player, random.Random(1))
        enemies = plan["enemies"]
        self.assertEqual(len(enemies), 9)                     # a small desktop reuses its files
        self.assertEqual([i + 1 for i, e in enumerate(enemies) if e["boss"]], [3, 6, 9])
        self.assertEqual(enemies[-1]["name"], "Recycle Bin")
        self.assertTrue(enemies[-1]["final"])
        for act in (enemies[0:3], enemies[3:6], enemies[6:9]):  # each act gets harder toward its boss
            steps = [e["difficulty"] for e in act]
            self.assertEqual(steps, sorted(steps))
        self.assertNotIn(player["name"], {e["name"] for e in enemies + plan["reserve"]})


class TestStats(unittest.TestCase):
    def test_same_file_always_gets_same_stats(self):
        self.assertEqual(base_stats(FighterClass.MAGE, "a.txt"), base_stats(FighterClass.MAGE, "a.txt"))

    def test_variation_stays_in_range(self):
        for i in range(200):
            stats = base_stats(FighterClass.BARBARIAN, f"file{i}.mp4")
            hp, atk, speed = BASE_STATS[FighterClass.BARBARIAN]
            self.assertLessEqual(abs(stats.hp - hp), hp * STAT_VARIATION + 1)
            self.assertLessEqual(abs(stats.speed - speed), speed * STAT_VARIATION + 1)


if __name__ == "__main__":
    unittest.main()
