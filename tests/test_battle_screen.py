# The battle screen: planning rounds, AUTO, animations, prompts, folders.
# Fonts are mocked out, so no window opens.
#
# Run from the project root:
#     python -m unittest discover -v

import random
import unittest
from unittest.mock import patch

from combat import Combatant
from combat.engine import CRIT_MULTIPLIER, DAMAGE_SPREAD, GOLD_PER_ENEMY, MANA_MAX
from ui.battle_screen import IMPACT_MS, BattleScreen

STEP_MS = 16


def make_screen(player=None, enemies=None, auto=False, seed=3, reserve=None, folders=None, loot=None):
    player = player or {"name": "quarterly_report.docx", "class": "Mage", "hp": 54, "atk": 20, "speed": 35}
    enemies = enemies or [{"name": "enemy_file.exe", "class": "Rogue", "hp": 80, "atk": 12, "speed": 40}]
    plan = {"enemies": enemies, "loot": loot or [], "reserve": reserve or [], "folders": folders or []}
    with patch("pygame.font.SysFont"):
        return BattleScreen(player, plan=plan, rng=random.Random(seed), auto=auto)


def run_until(screen, condition, max_ms=120_000):
    elapsed = 0
    while not condition():
        screen.update(STEP_MS)
        elapsed += STEP_MS
        if elapsed > max_ms:
            raise AssertionError("condition never became true")


class TestBattleScreen(unittest.TestCase):
    def setUp(self):
        self.screen = make_screen()

    def test_attack_damage(self):
        # attack() uses your fighter's ATK on its linked enemy
        action = self.screen.attack()
        hit = action.hits[0]
        if hit.kind == "dodge":
            self.assertEqual(self.screen.enemy_hp, 80)
            return
        low = round(20 * (1 - DAMAGE_SPREAD))
        high = round(20 * (1 + DAMAGE_SPREAD) * CRIT_MULTIPLIER)
        self.assertTrue(low <= hit.amount <= high)
        self.assertEqual(self.screen.enemy_hp, 80 - hit.amount)

    def test_enemy_defeat(self):
        self.screen.battle.enemies[0].hp = 1
        self.screen.run.rng.random = lambda: 0.99  # no dodge
        self.screen.attack()
        self.assertEqual(self.screen.enemy_hp, 0)
        self.assertTrue(self.screen.battle.won)
        self.assertIn("knocked out", self.screen.message)

    def test_manual_mode_waits_for_you_to_plan(self):
        run_until(self.screen, lambda: self.screen.phase == "plan")
        for _ in range(300):
            self.screen.update(STEP_MS)
        self.assertEqual(self.screen.phase, "plan")  # nothing happens until you choose
        self.screen.plan_move("attack")
        self.assertNotEqual(self.screen.phase, "plan")  # one fighter: the round starts right away

    def test_enemy_attacks_back_in_auto(self):
        self.screen.auto = True
        run_until(self.screen, lambda: self.screen.prompt is not None and self.screen.prompt["kind"] in ("won", "lost")
                  or (self.screen.prompt is not None and self.screen._prompt_action(
                      {"recruit_chance": "auto_round", "low_hp": "auto_round"}.get(self.screen.prompt["kind"],
                                                                                 self.screen.prompt["buttons"][0][1]))
                      and False))
        self.assertTrue(any(line.startswith("enemy_file.exe") or "enemy_file.exe uses" in line or
                            "dodged enemy_file.exe" in line for line in self.screen.log))

    def test_the_attacker_slides_over_and_back(self):
        run_until(self.screen, lambda: self.screen.phase == "plan")
        self.screen.plan_move("attack")
        me = self.screen.run.team[0]
        run_until(self.screen, lambda: self.screen.anim is not None and self.screen.anim["action"].actor is me)
        furthest = 0
        for _ in range((IMPACT_MS + 40) // STEP_MS):
            self.screen.update(STEP_MS)
            furthest = max(furthest, self.screen.offsets.get(id(me), [0, 0])[0])
        self.assertGreater(furthest, 150)
        run_until(self.screen, lambda: self.screen.anim is None or self.screen.anim["action"].actor is not me)
        self.assertNotIn(id(me), self.screen.offsets)


class TestTeamRounds(unittest.TestCase):
    def setUp(self):
        lead = {"name": "lead.exe", "class": "Rogue", "hp": 300, "atk": 2, "speed": 10}
        self.screen = make_screen(enemies=[lead, dict(lead, name="lead2.exe", boss=True)],
                                  reserve=[{"name": "extra.txt", "class": "Mage", "hp": 300, "atk": 2, "speed": 10}])
        run = self.screen.run
        run.team.append(Combatant.from_dict({"name": "clip.mp4", "class": "Barbarian", "hp": 90, "atk": 15,
                                             "speed": 30}, True))
        self.screen._start_battle()  # restart so the 2-fighter team gets 2 enemies
        run_until(self.screen, lambda: self.screen.phase == "plan")

    def test_whole_team_fights_and_each_one_is_planned_in_turn(self):
        team = self.screen.run.team
        self.assertEqual(len(self.screen.battle.enemies), 2)
        self.assertIs(self.screen.selected_fighter, team[0])
        self.screen.plan_move("attack")
        self.assertIs(self.screen.selected_fighter, team[1])   # next fighter's turn to plan
        self.screen.plan_move("attack")
        self.assertNotEqual(self.screen.phase, "plan")          # all planned: the round plays out
        run_until(self.screen, lambda: self.screen.phase == "plan")
        actors = [line.split(" hits ")[0] for line in self.screen.log if " hits " in line]
        self.assertIn("quarterly_report.docx", actors)
        self.assertIn("clip.mp4", actors)

    def test_attack_button_turns_into_the_skill_name(self):
        me = self.screen.selected_fighter
        me.mana = MANA_MAX
        self.assertEqual(self.screen.move_label(me, "attack"), "TRACK CHANGES")
        self.screen.plan_move("attack")
        self.screen.plan_move("attack")
        run_until(self.screen, lambda: self.screen.banner is not None)
        self.assertEqual(self.screen.banner["title"], "TRACK CHANGES")
        self.assertTrue(any(line.startswith("SPECIAL - quarterly_report.docx") for line in self.screen.log))

    def test_recruit_is_a_planned_move(self):
        enemy = self.screen.battle.target_of(self.screen.selected_fighter)
        enemy.hp = 30
        self.screen.run.rng.randint = lambda a, b: 1
        self.screen.plan_move("recruit")
        self.screen.plan_move("attack")
        run_until(self.screen, lambda: enemy.recruited)
        run_until(self.screen, lambda: self.screen.anim is None)
        self.assertTrue(any("agreed to join" in line for line in self.screen.log))

    def test_a_refusal_brings_a_counterattack(self):
        me = self.screen.selected_fighter
        enemy = self.screen.battle.target_of(me)
        enemy.hp = 30
        self.screen.run.rng.randint = lambda a, b: 100
        self.screen.plan_move("recruit")
        self.screen.plan_move("attack")
        run_until(self.screen, lambda: any("refused" in line for line in self.screen.log))
        run_until(self.screen, lambda: any(f"{enemy.name} lashes out" in line or "angry swing" in line
                                           for line in self.screen.log))


class TestSpeech(unittest.TestCase):
    def make(self, enemies, speech="lots"):
        heard = []
        def dialogue(situation, fighter):
            heard.append((situation, fighter["name"]))
            return f"{fighter['name']} says {situation}"
        with patch("pygame.font.SysFont"):
            screen = BattleScreen({"name": "me.docx", "class": "Mage", "hp": 500, "atk": 5, "speed": 40},
                                  plan={"enemies": enemies, "loot": []}, dialogue=dialogue,
                                  rng=random.Random(1), auto=True, speech=speech)
        return screen, heard

    def test_bosses_and_the_recycle_bin_use_their_own_lines(self):
        _, heard = self.make([{"name": "boss.zip", "class": "Barbarian", "hp": 50, "atk": 1, "speed": 10,
                               "boss": True}])
        self.assertEqual(heard[0], ("boss_intro", "boss.zip"))
        _, heard = self.make([{"name": "Recycle Bin", "class": "Barbarian", "hp": 50, "atk": 1, "speed": 10,
                               "boss": True, "final": True}])
        self.assertEqual(heard[0], ("recycle_bin_intro", "Recycle Bin"))

    def test_speech_off_means_no_bubbles(self):
        screen, heard = self.make([{"name": "x.txt", "class": "Mage", "hp": 300, "atk": 1, "speed": 10}],
                                  speech="off")
        run_until(screen, lambda: screen.battle.round > 3)
        self.assertEqual(heard, [])
        self.assertEqual(screen.bubbles, {})

    def test_lots_of_speech_during_a_fight(self):
        screen, heard = self.make([{"name": "x.txt", "class": "Mage", "hp": 300, "atk": 1, "speed": 10}])
        run_until(screen, lambda: screen.battle.round > 4)
        self.assertGreaterEqual(len([h for h in heard if h[0] in ("attack", "damage", "dodge")]), 4)


class TestAfterTheBattle(unittest.TestCase):
    def test_beating_a_boss_heals_the_team(self):
        screen = make_screen(enemies=[{"name": "boss.zip", "class": "Barbarian", "hp": 10, "atk": 1, "speed": 10,
                                       "boss": True}, {"name": "next.txt", "class": "Mage", "hp": 10, "atk": 1,
                                                        "speed": 10}])
        me = screen.run.team[0]
        me.hp = 5
        self.finish_battle(screen)
        self.assertEqual(me.hp, me.max_hp)
        self.assertEqual(screen.prompt["title"], "BOSS DEFEATED!")

    def finish_battle(self, screen):
        for enemy in screen.battle.enemies:
            enemy.hp = 0
        screen._battle_over()
        run_until(screen, lambda: screen.prompt is not None)

    def test_auto_pauses_for_loot_and_you_get_gold(self):
        screen = make_screen(auto=True, enemies=[{"name": "a.txt", "class": "Mage", "hp": 10, "atk": 1, "speed": 10,
                                                  "difficulty": 0.5}] * 2,
                             loot=[{"name": "cleanup.bat", "role": "Grenade"}])
        self.finish_battle(screen)
        self.assertEqual(screen.prompt["kind"], "loot")
        for _ in range(1000):
            screen.update(STEP_MS)
        self.assertEqual(screen.prompt["kind"], "loot")  # AUTO doesn't decide for you
        screen._prompt_action("take")
        self.assertEqual(screen.prompt["kind"], "between")
        self.assertEqual(screen.run.gold, round(GOLD_PER_ENEMY * 0.5))
        self.assertIn("No healing between battles", " ".join(screen.prompt["lines"]))
        self.assertEqual([i["name"] for i in screen.run.inventory], ["cleanup.bat"])

    def test_folders_can_be_visited_between_battles(self):
        folders = [{"name": "Projects", "residents": [
            {"kind": "shop", "data": {"name": "fix.bat", "role": "Grenade"}},
            {"kind": "teacher", "data": {"name": "deck.pptx", "class": "Mage", "hp": 60, "atk": 18, "speed": 40}},
            {"kind": "hire", "data": {"name": "mockup.png", "class": "Rogue", "hp": 60, "atk": 12, "speed": 65}}]}]
        screen = make_screen(folders=folders, enemies=[{"name": "a.txt", "class": "Mage", "hp": 10, "atk": 1,
                                                        "speed": 10}] * 2)
        self.finish_battle(screen)
        screen.run.gold = 200
        screen._prompt_action("continue") if screen.prompt["kind"] != "between" else None
        actions = [a for _, a, _ in screen.prompt["buttons"]]
        self.assertIn("folder:0", actions)
        screen._prompt_action("folder:0")
        self.assertEqual(screen.prompt["kind"], "folder")
        screen._prompt_action("teacher:1")
        self.assertEqual(screen.prompt["kind"], "teach")
        screen._prompt_action("teach:0")
        self.assertEqual(screen.run.team[0].skill.name, "Keynote Speech")
        self.assertEqual(screen.prompt["kind"], "folder")          # back in the folder
        screen._prompt_action("hire:2")
        self.assertEqual(screen.run.team[1].name, "mockup.png")
        screen._prompt_action("continue")
        screen._prompt_action("leave_folder")
        self.assertEqual(screen.prompt["kind"], "between")

    def test_full_team_swap_and_skill_gift(self):
        screen = make_screen(enemies=[{"name": "a.txt", "class": "Mage", "hp": 10, "atk": 1, "speed": 10}] * 2)
        run = screen.run
        for name in ("one.mp4", "two.zip"):
            run.team.append(Combatant.from_dict({"name": name, "class": "Rogue", "hp": 50, "atk": 10,
                                                 "speed": 40}, True))
        run.joining.append(Combatant.from_dict({"name": "new.pdf", "class": "Mage", "hp": 50, "atk": 10,
                                                "speed": 40}, True))
        self.finish_battle(screen)
        self.assertEqual(screen.prompt["kind"], "team_full")
        run.rng.random = lambda: 0.0  # a gift, and it's a skill
        screen._prompt_action("release:1")
        self.assertEqual(screen.prompt["kind"], "teach")
        screen._prompt_action("teach:0")
        self.assertEqual(run.team[0].skill.name, "Buffering Barrage")
        self.assertEqual([m.name for m in run.team], ["quarterly_report.docx", "two.zip", "new.pdf"])


if __name__ == "__main__":
    unittest.main()
