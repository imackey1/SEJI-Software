# Desktop mode, tested against a pretend desktop (desktop/fake.py) so it
# runs anywhere. The real-Windows part (desktop/explorer.py) has to be
# checked by hand on a Windows PC: python run_game.py --desktop
#
# Run from the project root:
#     python -m unittest discover -v

import random
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from combat import Combatant
from desktop import DesktopSession, recover_from_crash
from desktop.session import latest_backup, restore_from_backup, sweep
from desktop.overlay import clear_view, restore_view, should_minimize
from desktop.fake import FakeDesktop
from ui.desktop_battle import DesktopBattleScreen

STEP_MS = 16
LABELS = ["Recycle Bin", "quarterly_report", "vacation_clip", "Chrome", "notes"]


def fighter(filename, cls="Mage", hp=60, atk=20, speed=45, display=None):
    meta = SimpleNamespace(filename=filename, name=display or filename)
    return {"name": filename, "class": cls, "hp": hp, "atk": atk, "speed": speed, "metadata": meta}


class TestSession(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.recovery = Path(self._tmp.name) / "moved.json"
        self.desktop = FakeDesktop(LABELS)
        self.start = list(self.desktop.positions)
        self.session = DesktopSession(self.desktop, recovery_file=self.recovery)

    def tearDown(self):
        self._tmp.cleanup()

    def test_finds_icons_whether_or_not_extensions_are_shown(self):
        self.assertEqual(self.session.find(fighter("quarterly_report.docx")), 1)  # extension hidden
        self.assertEqual(self.session.find(fighter("Chrome.lnk", display="Chrome")), 3)
        self.assertIsNone(self.session.find(fighter("not_on_desktop.txt")))

    def test_the_recycle_bin_is_found_by_its_own_language(self):
        desktop = FakeDesktop(["Papperskorg", "notes"])
        session = DesktopSession(desktop, recovery_file=self.recovery)
        bin_fighter = {"name": "Recycle Bin", "final": True, "desktop_label": "Papperskorg"}
        self.assertEqual(session.find(bin_fighter), 0)

    def test_moved_icons_all_go_back_home(self):
        self.session.begin()
        self.session.move_center_to(1, 600, 300)
        self.session.move_center_to(2, 900, 300)
        self.assertNotEqual(self.desktop.positions[1], self.start[1])
        self.assertFalse(self.desktop.get_snap())  # grid snapping off while fighting

        self.session.restore_all()

        self.assertEqual(self.desktop.positions, self.start)
        self.assertTrue(self.desktop.get_snap())  # and back on afterward
        self.assertFalse(self.recovery.exists())

    def test_icons_are_put_back_after_a_crash(self):
        self.session.begin()
        self.session.move_center_to(1, 600, 300)
        self.assertTrue(self.recovery.exists())  # written before anything moved

        # The game "crashes" here: no restore_all(). Next launch:
        restored = recover_from_crash(self.desktop, self.recovery)

        self.assertEqual(restored, 1)
        self.assertEqual(self.desktop.positions[1], self.start[1])
        self.assertFalse(self.recovery.exists())

    def test_auto_arrange_means_icons_are_never_touched(self):
        desktop = FakeDesktop(LABELS, auto_arrange=True)
        session = DesktopSession(desktop, recovery_file=self.recovery)
        session.move_center_to(1, 600, 300)
        self.assertFalse(session.can_move)
        self.assertEqual(desktop.moves, 0)


class TrackedDesktop(FakeDesktop):
    """A pretend desktop that remembers which real file each icon is, even when Explorer renumbers."""

    def __init__(self, labels, **kw):
        super().__init__(labels, **kw)
        self.ids = list(range(len(labels)))
        self.quirk = (0, 0)  # Windows sometimes lands an icon a few pixels off

    def add_file(self, label, at=0, pos=(600, 600)):
        super().add_file(label, at, pos)
        self.ids.insert(at, 1000 + len(self.ids))

    def remove(self, at):
        del self.labels[at], self.positions[at], self.ids[at]

    def set_position(self, index, x, y):
        super().set_position(index, x + self.quirk[0], y + self.quirk[1])

    def where(self):
        return {i: p for i, p in zip(self.ids, self.positions) if i < 1000}


class TestIconsAlwaysGoHome(unittest.TestCase):
    """Real desktops renumber icons, repeat names, and place icons imprecisely. None of it may strand an icon."""

    LABELS = ["Recycle Bin", "notes", "notes", "photo", "budget", "game", "setup", "clip"]

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.desktop = TrackedDesktop(self.LABELS)
        self.before = self.desktop.where()
        self.session = DesktopSession(self.desktop, recovery_file=Path(self._tmp.name) / "moved.json")

    def tearDown(self):
        self._tmp.cleanup()

    def glide(self, handles, steps=5):
        for k in range(steps):
            for j, h in enumerate(handles):
                self.session.move_center_to(h, 400 + 10 * k + 60 * j, 300)

    def assert_all_home(self):
        now = self.desktop.where()  # (a file deleted mid-fight is simply gone)
        self.assertEqual(now, {i: p for i, p in self.before.items() if i in now})

    def test_files_appearing_and_disappearing_mid_fight(self):
        a, b = self.session.find({"name": "notes"}), self.session.find({"name": "notes"})
        self.session.begin()
        self.glide([a, b])
        self.desktop.add_file("download.zip", at=0)   # Explorer renumbers every icon
        self.glide([a, b])
        self.desktop.remove(3)                          # and again
        self.glide([a, b])
        self.session.restore_all()
        self.assert_all_home()

    def test_found_before_a_renumbering_moved_after(self):
        clip = self.session.find({"name": "clip"})
        self.session.begin()
        self.desktop.add_file("screenshot.png", at=0)
        self.glide([clip])
        self.session.restore_all()
        self.assert_all_home()

    def test_windows_placing_icons_a_few_pixels_off(self):
        self.desktop.quirk = (13, 0)
        handles = [self.session.find({"name": n}) for n in ("photo", "budget")]
        self.session.begin()
        self.glide(handles)
        self.session.restore_all()
        self.assert_all_home()

    def test_crash_with_two_icons_of_the_same_name(self):
        second_notes = self.session.find({"name": "notes"}) or 1
        self.session.begin()
        self.session.move_center_to(2, 600, 300)  # the SECOND "notes"
        self.desktop.add_file("new.txt", at=1)
        recover_from_crash(self.desktop, self.session.recovery_file)  # crash; next launch
        self.assert_all_home()

    def test_the_sweep_fixes_an_icon_the_game_never_meant_to_move(self):
        self.session.begin()
        self.desktop.positions[5] = (900, 500)  # moved by mistake
        self.assertEqual(self.session.restore_all(), 1)
        self.assert_all_home()

    def test_restore_from_the_saved_layout(self):
        self.session.begin()
        self.glide([self.session.find({"name": "photo"})])
        backup = latest_backup(Path(self._tmp.name) / "layout_backups")
        self.assertIsNotNone(backup)
        restore_from_backup(self.desktop, backup)
        self.assert_all_home()


class TestHidingWindows(unittest.TestCase):
    """The fight happens on the desktop itself, so open windows get minimized for it."""

    def window(self, **changes):
        base = {"visible": True, "minimized": False, "own": False, "owner": False, "title": "Notes - Word",
                "class_name": "OpusApp", "ex_style": 0, "cloaked": False}
        base.update(changes)
        return base

    def test_ordinary_app_windows_are_minimized(self):
        self.assertTrue(should_minimize(self.window()))

    def test_the_desktop_taskbar_game_and_odd_windows_are_left_alone(self):
        for changes in ({"class_name": "Progman"}, {"class_name": "Shell_TrayWnd"}, {"own": True},
                        {"visible": False}, {"minimized": True}, {"owner": True}, {"title": ""},
                        {"cloaked": True}, {"ex_style": 0x80}):
            with self.subTest(**changes):
                self.assertFalse(should_minimize(self.window(**changes)))

    def test_does_nothing_off_windows(self):
        self.assertEqual(clear_view(), [])
        restore_view([])  # no error


class TestDesktopBattle(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.desktop = FakeDesktop(LABELS)
        self.start = list(self.desktop.positions)
        session = DesktopSession(self.desktop, recovery_file=Path(self._tmp.name) / "moved.json")
        player = fighter("quarterly_report.docx", hp=500, atk=60)
        enemies = [fighter("vacation_clip.mp4", cls="Barbarian", hp=40, atk=5, speed=20),
                   dict(fighter("notes.txt", cls="Mage", hp=40, atk=5, speed=20), boss=True)]
        reserve = [fighter("Chrome.lnk", display="Chrome", cls="Rogue", hp=40, atk=5, speed=20)]
        with patch("pygame.font.SysFont"):
            self.battle = DesktopBattleScreen(player, session, (1280, 720),
                                              plan={"enemies": enemies, "loot": [], "reserve": reserve},
                                              rng=random.Random(2), auto=False)

    def tearDown(self):
        self._tmp.cleanup()

    def run_for(self, ms):
        for _ in range(ms // STEP_MS):
            self.battle.update(STEP_MS)

    def icon_center(self, index):
        return self.battle.session.icon_center(index)

    def until_planning(self):
        for _ in range(1000):
            if self.battle.phase == "plan":
                return
            self.battle.update(STEP_MS)
        self.fail("never got to plan a round")

    def assert_at_home(self, fighter, index, delta=3):
        x, y = self.icon_center(index)
        hx, hy = self.battle.home(fighter)
        self.assertAlmostEqual(x, hx, delta=delta)
        self.assertAlmostEqual(y, hy, delta=delta)

    def test_real_icons_glide_into_the_arena(self):
        self.run_for(1000)
        self.assert_at_home(self.battle.run.team[0], 1)
        self.assert_at_home(self.battle.battle.enemies[0], 2)

    def test_the_whole_team_and_the_whole_enemy_group_are_out_at_once(self):
        run = self.battle.run
        run.team.append(Combatant.from_dict(fighter("Chrome.lnk", display="Chrome", cls="Rogue"), is_player=True))
        run.reserve = []
        self.battle._start_battle()  # battle 2 (a boss): 2 of you vs 2 of them
        self.run_for(1000)
        self.assertEqual(len(self.battle.battle.enemies), 2)
        self.assert_at_home(run.team[0], 1)
        self.assert_at_home(run.team[1], 3)          # your teammate's real icon
        self.assert_at_home(self.battle.battle.enemies[0], 4)  # notes
        self.assert_at_home(self.battle.battle.enemies[1], 2)  # vacation_clip, back as an extra

    def test_the_real_icon_lunges_at_its_target(self):
        self.until_planning()
        self.battle.plan_move("attack")
        home_x = self.icon_center(1)[0]
        furthest = home_x
        for _ in range(200):
            self.battle.update(STEP_MS)
            furthest = max(furthest, self.icon_center(1)[0])
        self.assertGreater(furthest - home_x, 300)  # slid most of the way across

    def test_a_recruit_walks_over_to_your_side(self):
        self.until_planning()
        enemy = self.battle.battle.enemies[0]
        enemy.hp = 10
        self.battle.run.rng.randint = lambda a, b: 1
        self.battle.plan_move("recruit")
        for _ in range(1000):
            if self.battle.prompt is not None:
                break
            self.battle.update(STEP_MS)
        self.battle._prompt_action("continue")   # JOINED YOUR TEAM!
        self.assertEqual(self.battle.prompt["kind"], "between")
        self.battle._prompt_action("next")
        self.run_for(1000)
        recruit = self.battle.run.team[1]
        self.assertEqual(recruit.name, "vacation_clip.mp4")
        self.assert_at_home(recruit, 2)           # same desktop icon, now on your side

    def test_a_new_fighter_never_inherits_an_old_fighters_icon(self):
        old = self.battle.run.team[0]
        new = Combatant.from_dict(fighter("Recycle Bin"))
        # Pretend Python handed the new fighter the old one's id() number
        self.battle.handles[id(new)] = (old, self.battle.handle(old))
        self.assertEqual(self.battle.handle(new), 0)  # its own icon: the Recycle Bin

    def test_if_windows_stops_answering_the_fight_goes_on_with_copies(self):
        self.until_planning()
        def broken(*args):
            raise OSError("Explorer restarted")
        self.battle.session.move_center_to = broken
        self.battle.plan_move("attack")
        for _ in range(200):
            self.battle.update(STEP_MS)           # no crash
        self.assertFalse(self.battle.icons_ok)
        self.assertFalse(self.battle.is_real(self.battle.run.team[0]))
        self.battle.close()                      # and the icons still go home
        self.assertEqual(self.desktop.positions, self.start)

    def test_a_second_run_moves_the_icons_again(self):
        self.battle.close()
        session = self.battle.session
        with patch("pygame.font.SysFont"):
            again = DesktopBattleScreen(fighter("quarterly_report.docx", hp=500, atk=60), session, (1280, 720),
                                        plan={"enemies": [fighter("vacation_clip.mp4", hp=40)], "loot": []},
                                        rng=random.Random(3))
        for _ in range(1000 // STEP_MS):
            again.update(STEP_MS)
        self.assertNotEqual(self.desktop.positions[1], self.start[1])  # out in the arena again
        again.close()
        self.assertEqual(self.desktop.positions, self.start)

    def test_a_file_landing_on_the_desktop_mid_battle(self):
        self.battle.auto = True
        self.run_for(2000)
        self.desktop.add_file("Screenshot 2026-12-03.png", at=0)  # Explorer renumbers mid-fight
        self.run_for(3000)
        self.battle.close()
        del self.desktop.labels[0], self.desktop.positions[0]
        self.assertEqual(self.desktop.positions, self.start)

    def test_icons_dragged_by_hand_mid_fight(self):
        self.until_planning()                        # nothing animating: waiting for you
        self.run_for(1000)
        self.desktop.positions[1] = (40, 600)        # your fighter, dragged out of the arena
        self.desktop.positions[3] = (700, 500)       # a bystander icon, dragged too
        self.run_for(1000)
        self.assertNotEqual(self.desktop.positions[1], (40, 600))  # pulled back into the arena
        self.battle.close()
        self.assertEqual(self.desktop.positions, self.start)       # and everything reset

    def test_everything_goes_home_when_the_battle_closes(self):
        self.battle.auto = True
        self.run_for(3000)
        self.battle.close()
        self.assertEqual(self.desktop.positions, self.start)


if __name__ == "__main__":
    unittest.main()
