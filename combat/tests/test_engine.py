# The combat rules: team vs enemy groups, links, rounds, mana and skills,
# items, gold, recruiting, folders.
#
# Run from the project root:
#     python -m unittest discover -v

import random
import unittest

from combat import Battle, Combatant, Run
from combat.engine import (
    BOSS_GOLD_BONUS,
    EXTRA_ENEMY_FACTOR,
    DODGE_MAX,
    DODGE_MIN,
    EQUIPMENT_ATK_BONUS,
    GOLD_PER_ENEMY,
    GRENADE_DAMAGE,
    INVENTORY_SIZE,
    MANA_MAX,
    GOLD_PER_ENEMY as _GPE,
    SKILL_PRICE,
    TEAM_SIZE,
    dodge_chance,
)
from combat.skills import SKILLS, file_family, native_skill_key, skill_for


def fighter(name="f.foo", cls="Mage", hp=60, atk=20, speed=45, player=False, **extra):
    data = {"name": name, "class": cls, "hp": hp, "atk": atk, "speed": speed, **extra}
    return Combatant.from_dict(data, player)


def no_luck(rng):
    """Dice that never dodge, crit or vary damage."""
    rng.random = lambda: 0.99
    rng.uniform = lambda a, b: 1.0
    return rng


class TestGroupBattles(unittest.TestCase):
    def setUp(self):
        self.team = [fighter("a.foo", player=True, speed=60), fighter("b.foo", player=True, speed=40)]
        self.enemies = [fighter("x.foo", speed=50), fighter("y.foo", speed=30)]
        self.battle = Battle(self.team, self.enemies, random.Random(1))

    def test_each_fighter_is_linked_to_one_opponent(self):
        self.assertIs(self.battle.target_of(self.team[0]), self.enemies[0])
        self.assertIs(self.battle.target_of(self.team[1]), self.enemies[1])
        self.assertIs(self.battle.target_of(self.enemies[1]), self.team[1])

    def test_when_the_linked_enemy_falls_it_moves_on_to_the_next(self):
        self.enemies[1].hp = 0
        self.assertIs(self.battle.target_of(self.team[1]), self.enemies[0])

    def test_rounds_go_in_speed_order_and_include_both_sides(self):
        order = [f.name for f in self.battle.turn_order()]
        self.assertEqual(order, ["a.foo", "x.foo", "b.foo", "y.foo"])

    def test_battle_ends_when_one_side_is_out(self):
        for e in self.enemies:
            e.hp = 0
        self.assertTrue(self.battle.won and self.battle.over)
        for m in self.team:
            m.hp = 0
        self.assertTrue(self.battle.lost)

    def test_dodge_chance_stays_in_bounds(self):
        self.assertEqual(dodge_chance(fighter(speed=1), fighter(cls="Rogue", speed=500)), DODGE_MAX)
        self.assertEqual(dodge_chance(fighter(speed=500), fighter(speed=1)), DODGE_MIN)


class TestManaAndSkills(unittest.TestCase):
    def test_basic_attacks_fill_mana_then_the_next_attack_is_the_skill(self):
        me = fighter("clip.mp4", cls="Barbarian", player=True, hp=999)
        them = fighter("big.foo", hp=9999)
        battle = Battle([me], [them], no_luck(random.Random(1)))
        kinds = [battle.attack(me).kind for _ in range(4)]
        self.assertEqual(kinds, ["attack", "attack", "attack", "skill"])   # Barbarians: 3 attacks to fill
        self.assertEqual(me.mana, 0)                                       # used up

    def test_mages_charge_faster(self):
        mage = fighter("notes.foo", cls="Mage", player=True)
        battle = Battle([mage], [fighter(hp=9999)], no_luck(random.Random(1)))
        battle.attack(mage)
        battle.attack(mage)
        self.assertGreaterEqual(mage.mana, MANA_MAX)

    def test_every_file_type_has_its_own_skill(self):
        cases = {"clip.mp4": "Buffering Barrage", "photo.jpg": "Flash Photo", "essay.docx": "Track Changes",
                 "paper.pdf": "Read-Only", "budget.xlsx": "#DIV/0!", "deck.pptx": "Keynote Speech",
                 "notes.txt": "Wall of Text", "setup.exe": "Execute", "stuff.zip": "Zip Bomb",
                 "tool.py": "Infinite Loop", "save.dat": "Corrupt Data", "song.mp3": "Bass Drop"}
        for name, skill in cases.items():
            with self.subTest(name=name):
                self.assertEqual(skill_for({"name": name, "class": "Mage"}).name, skill)

    def test_the_recycle_bin_has_its_own_skill(self):
        from game import RECYCLE_BIN
        self.assertEqual(skill_for(RECYCLE_BIN).name, "Empty Recycle Bin")
        self.assertEqual(skill_for(RECYCLE_BIN).effect, "aoe")

    def test_unknown_types_fall_back_to_their_class(self):
        self.assertEqual(file_family("thing.weird"), "")
        self.assertEqual(native_skill_key({"name": "thing.weird", "class": "Rogue"}), "backstab")
        self.assertEqual(native_skill_key({"name": "thing.weird", "class": "Barbarian"}), "overwrite")

    def ready(self, name, cls="Mage", **kw):
        return fighter(name, cls=cls, player=True, **kw)

    def charged(self, battle, f):
        """A battle with `f` already holding a full mana meter."""
        f.mana = MANA_MAX
        return battle

    def test_video_hits_three_times(self):
        me = self.ready("clip.mp4", atk=10)
        battle = self.charged(Battle([me], [fighter(hp=999)], no_luck(random.Random(1))), me)
        action = battle.attack(me)
        self.assertEqual(len(action.hits), 3)
        self.assertEqual([h.amount for h in action.hits], [6, 6, 6])
        self.assertTrue(action.callout)  # it shouts its own line

    def test_area_skills_hit_every_enemy(self):
        me = self.ready("stuff.zip")
        enemies = [fighter("x", hp=999), fighter("y", hp=999), fighter("z", hp=999)]
        action = self.charged(Battle([me], enemies, no_luck(random.Random(1))), me).attack(me)
        self.assertEqual({h.target.name for h in action.hits}, {"x", "y", "z"})

    def test_stun_skips_the_targets_next_turn(self):
        me = self.ready("tool.py")
        them = fighter(hp=999)
        battle = self.charged(Battle([me], [them], no_luck(random.Random(1))), me)
        battle.attack(me)
        self.assertEqual(battle.attack(them).kind, "stunned")
        self.assertEqual(battle.attack(them).kind, "attack")  # only one turn

    def test_burn_ticks_at_the_end_of_rounds(self):
        me = self.ready("budget.xlsx", atk=20)
        them = fighter(hp=999)
        battle = self.charged(Battle([me], [them], no_luck(random.Random(1))), me)
        battle.attack(me)
        hp = them.hp
        ticks = battle.end_round()
        self.assertEqual(ticks[0].kind, "burn")
        self.assertEqual(them.hp, hp - 7)  # 35% of 20 ATK

    def test_support_skills_heal_or_shield_the_team(self):
        doc = self.ready("essay.docx")
        hurt = fighter("ally.foo", player=True, hp=100)
        hurt.hp = 10
        self.charged(Battle([doc, hurt], [fighter(hp=999)], no_luck(random.Random(1))), doc).attack(doc)
        self.assertEqual(hurt.hp, 32)  # +22% of 100

        pdf = self.ready("paper.pdf", hp=100)
        ally = fighter("ally.foo", player=True, hp=100)
        enemy = fighter(atk=40, hp=999)
        battle = self.charged(Battle([pdf, ally], [enemy], no_luck(random.Random(1))), pdf)
        battle.attack(pdf)
        self.assertEqual(ally.shield, 30)
        battle.links[id(enemy)] = ally
        battle.attack(enemy)
        self.assertEqual(ally.hp, 100 - 10)  # 30 of the 40 soaked up

    def test_execute_doubles_on_a_weak_target(self):
        me = self.ready("setup.exe", atk=10)
        them = fighter(hp=100)
        them.hp = 30
        hit = self.charged(Battle([me], [them], no_luck(random.Random(1))), me).attack(me).hits[0]
        self.assertEqual(hit.amount, 30)  # 1.5 x 10 x 2

    def test_enemies_use_skills_too(self):
        me = fighter(player=True, hp=9999)
        them = fighter("setup.exe", cls="Rogue", hp=9999)
        battle = Battle([me], [them], no_luck(random.Random(1)))
        kinds = [battle.attack(them).kind for _ in range(4)]
        self.assertIn("skill", kinds)


class TestRunsItemsAndGold(unittest.TestCase):
    def make_run(self, reserve=(), loot=()):
        player = {"name": "me.foo", "class": "Barbarian", "hp": 100, "atk": 15, "speed": 30}
        enemies = [{"name": f"lead{i}.foo", "class": "Rogue", "hp": 50, "atk": 10, "speed": 50,
                    "base_hp": 60, "base_atk": 12, "difficulty": d} for i, d in enumerate((0.5, 0.8, 1.0))]
        enemies[-1]["boss"] = True  # the 3rd battle is a boss
        reserve = list(reserve) or [{"name": f"extra{i}.foo", "class": "Mage", "hp": 60, "atk": 20, "speed": 40}
                                    for i in range(4)]
        return Run(player, enemies, list(loot), random.Random(4), reserve=reserve)

    def test_group_size_follows_your_standing_team(self):
        run = self.make_run()
        self.assertEqual(len(run.start_next_battle().enemies), 1)
        run.team.append(fighter("ally.foo", player=True))
        run.team.append(fighter("ally2.foo", player=True))
        battle = run.start_next_battle()
        self.assertEqual(len(battle.enemies), 2)            # one fewer than your 3
        extra = battle.enemies[1]
        self.assertEqual(extra.max_hp, round(60 * 0.8 * EXTRA_ENEMY_FACTOR))  # scaled to this battle's difficulty
        boss_battle = run.start_next_battle()
        self.assertEqual(len(boss_battle.enemies), 3)       # bosses bring the full count
        self.assertEqual(len({e.name for e in boss_battle.enemies}), 3)

    def test_gold_scales_with_difficulty(self):
        run = self.make_run()
        run.start_next_battle()
        run.battle.enemies[0].hp = 0
        self.assertEqual(run.battle_reward(), round(GOLD_PER_ENEMY * 0.5))
        run.start_next_battle()
        run.battle.enemies[0].hp = 0
        self.assertGreater(run.battle_reward(), round(GOLD_PER_ENEMY * 0.5))

    def test_no_healing_between_battles(self):
        run = self.make_run()
        run.start_next_battle()
        ally = fighter("ally.foo", player=True, hp=100)
        run.team.append(ally)
        run.team[0].hp = 10
        ally.hp = 0
        run.battle.enemies[0].hp = 0
        self.assertEqual(run.finish_battle()["healed"], False)
        run.start_next_battle()
        self.assertEqual(run.team[0].hp, 10)  # still hurt
        self.assertEqual(ally.hp, 0)          # still knocked out

    def test_beating_a_boss_heals_and_revives_the_team(self):
        run = self.make_run()
        run.start_next_battle()
        run.start_next_battle()
        run.start_next_battle()               # battle 3 is the boss
        ally = fighter("ally.foo", player=True, hp=100)
        run.team.append(ally)
        run.team[0].hp, ally.hp = 10, 0
        for enemy in run.battle.enemies:
            enemy.hp = 0
        result = run.finish_battle()
        self.assertTrue(result["healed"])
        self.assertEqual((run.team[0].hp, ally.hp), (100, 100))
        self.assertEqual(result["gold"], round(_GPE * 1.0) * len(run.battle.enemies) + BOSS_GOLD_BONUS)

    def test_heal_goes_to_the_most_hurt_fighter(self):
        run = self.make_run()
        run.start_next_battle()
        ally = fighter("ally.foo", player=True, hp=100)
        run.team.append(ally)
        ally.hp = 20
        run.inventory = [{"name": "a.bak", "role": "Heal"}]
        action = run.act(run.team[0], ("item", run.inventory[0]))
        self.assertIs(action.target, ally)
        self.assertEqual(ally.hp, 60)
        self.assertEqual(run.inventory, [])

    def test_grenade_hits_the_users_target(self):
        run = self.make_run()
        battle = run.start_next_battle()
        run.inventory = [{"name": "x.bat", "role": "Grenade"}]
        run.act(run.team[0], ("item", run.inventory[0]))
        self.assertEqual(battle.enemies[0].hp, battle.enemies[0].max_hp - GRENADE_DAMAGE)

    def test_equipment_and_inventory_limit(self):
        run = self.make_run()
        run.take({"name": "settings.ini", "role": "Equipment"})
        self.assertEqual(run.team[0].atk, 15 + EQUIPMENT_ATK_BONUS)
        for i in range(INVENTORY_SIZE + 2):
            run.take({"name": f"h{i}.bak", "role": "Heal"})
        self.assertEqual(len(run.inventory), INVENTORY_SIZE)

    def test_a_whole_run_can_be_played_out(self):
        run = self.make_run()
        run.team[0].atk = 500
        while True:
            battle = run.start_next_battle()
            while not battle.over:
                for f in battle.turn_order():
                    run.act(f)
                battle.end_round()
            run.battle_reward()
            if not run.has_next_battle:
                break
        self.assertTrue(run.won)
        self.assertGreater(run.gold, 0)


class TestRecruitment(unittest.TestCase):
    def make_run(self, enemy_class="Barbarian", traits=(), enemy_traits=(), boss=False):
        player = {"name": "me.mp4", "class": "Barbarian", "hp": 100, "atk": 15, "speed": 30, "traits": list(traits)}
        enemies = [{"name": "them.mp4", "class": enemy_class, "hp": 40, "atk": 8, "speed": 30,
                    "base_hp": 90, "base_atk": 16, "traits": list(enemy_traits), "boss": boss},
                   {"name": "next.txt", "class": "Mage", "hp": 40, "atk": 8, "speed": 30}]
        run = Run(player, enemies, [], random.Random(7))
        run.start_next_battle()
        self.me, self.them = run.team[0], run.battle.enemies[0]
        return run

    def chance_at(self, run, hp_left):
        run.battle.enemies[0].hp = hp_left
        return run.recruitment_chance(run.team[0]).compatibility_pct

    def test_no_chance_until_you_land_a_hit(self):
        run = self.make_run()
        self.assertEqual(self.chance_at(run, 40), 0)
        self.assertFalse(run.can_recruit(run.team[0]))
        self.chance_at(run, 39)
        self.assertTrue(run.can_recruit(run.team[0]))

    def test_formula_is_damage_dealt_times_compatibility(self):
        stranger = self.make_run(enemy_class="Rogue")                          # x0.70
        same_class = self.make_run()                                            # x1.00
        friends = self.make_run(traits=["small", "video", "old"], enemy_traits=["small", "video", "new"])  # x1.20
        self.assertEqual(self.chance_at(stranger, 20), 35)
        self.assertEqual(self.chance_at(same_class, 20), 50)
        self.assertEqual(self.chance_at(friends, 20), 60)
        self.assertEqual(self.chance_at(friends, 1), 95)  # never a sure thing

    def test_bosses_are_harder_to_recruit_and_the_recycle_bin_never_joins(self):
        normal, boss = self.make_run(), self.make_run(boss=True)
        self.assertLess(self.chance_at(boss, 10), self.chance_at(normal, 10))
        final = self.make_run(boss=True)
        final.battle.enemies[0].data["final"] = True
        self.assertEqual(self.chance_at(final, 1), 0)

    def test_a_yes_takes_it_out_of_the_fight_and_it_joins_after(self):
        run = self.make_run()
        run.battle.enemies[0].hp = 10
        run.rng.randint = lambda a, b: 1
        action = run.act(run.team[0], "recruit")
        self.assertEqual(action.kind, "recruit")
        self.assertTrue(run.battle.won)          # the only enemy left the fight
        self.assertEqual(len(run.team), 1)       # not yet...
        recruit = run.next_joiner()              # ...it joins once the battle's over
        self.assertIs(run.team[1], recruit)
        self.assertEqual((recruit.max_hp, recruit.atk), (90, 16))  # its real stats
        self.assertEqual(recruit.hp, round(90 * 0.50))             # at least half its HP (it had a quarter)

    def test_a_no_brings_a_sure_crit_counterattack_and_lowers_compatibility(self):
        run = self.make_run()
        them = run.battle.enemies[0]
        them.hp = 20
        before = run.recruitment_chance(run.team[0]).compatibility_pct
        run.rng.randint = lambda a, b: 100
        action = run.act(run.team[0], "recruit")
        self.assertEqual(action.kind, "refused")
        run.rng.random = lambda: 0.99  # no dodge
        counter = run.battle.counterattack(them, run.team[0])
        self.assertEqual(counter.hits[0].kind, "crit")
        self.assertLess(run.recruitment_chance(run.team[0]).compatibility_pct, before)

    def test_full_team_means_someone_leaves_and_they_can_teach_their_skill(self):
        run = self.make_run()
        run.team += [fighter("ally1.mp4", cls="Rogue", player=True), fighter("ally2.txt", player=True)]
        run.battle.enemies[0].hp = 10
        run.rng.randint = lambda a, b: 1
        run.act(run.team[0], "recruit")
        run.next_joiner()
        self.assertEqual(run.pending_recruit.name, "them.mp4")
        self.assertEqual([m.name for m in run.releasable()], ["ally1.mp4", "ally2.txt"])  # never you

        run.rng.random = lambda: 0.0  # a gift, and it's a skill
        gift = run.release(run.team[1])
        self.assertEqual(gift["kind"], "skill")
        self.assertEqual(gift["skill"], "buffering_barrage")
        self.assertEqual([m.name for m in run.team], ["me.mp4", "ally2.txt", "them.mp4"])
        run.teach(run.team[1], gift["skill"])
        self.assertEqual(run.team[1].skill.name, "Buffering Barrage")


class TestFolders(unittest.TestCase):
    def make_run(self, gold=100):
        folders = [{"name": "Projects", "residents": [
            {"kind": "shop", "data": {"name": "fix.bat", "role": "Grenade"}},
            {"kind": "teacher", "data": {"name": "deck.pptx", "class": "Mage", "hp": 60, "atk": 18, "speed": 40}},
            {"kind": "hire", "data": {"name": "mockup.png", "class": "Rogue", "hp": 60, "atk": 12, "speed": 65}},
        ]}]
        run = Run({"name": "me.foo", "class": "Barbarian", "hp": 100, "atk": 15, "speed": 30},
                  [{"name": "e.foo", "class": "Rogue", "hp": 40, "atk": 8, "speed": 30}], [], random.Random(1),
                  folders=folders)
        run.gold = gold
        return run, run.folders[0].residents

    def test_shops_sell_items(self):
        run, (shop, _, _) = self.make_run()
        run.buy_item(shop)
        self.assertEqual(run.inventory[0]["name"], "fix.bat")
        self.assertEqual(run.gold, 75)
        self.assertTrue(shop.sold)

    def test_teachers_teach_their_skill(self):
        run, (_, teacher, _) = self.make_run()
        run.learn_from(teacher, run.team[0])
        self.assertEqual(run.team[0].skill.name, "Keynote Speech")
        self.assertEqual(run.gold, 100 - SKILL_PRICE)

    def test_hiring_costs_gold_and_adds_a_teammate(self):
        run, (_, _, hire) = self.make_run()
        joined = run.hire(hire)
        self.assertIs(run.team[1], joined)
        self.assertEqual(run.gold, 100 - hire.price)

    def test_no_gold_no_deal(self):
        run, (shop, teacher, hire) = self.make_run(gold=0)
        self.assertEqual(run.buy_item(shop), "Can't buy that.")
        self.assertIsNone(run.hire(hire))
        self.assertEqual(run.inventory, [])


if __name__ == "__main__":
    unittest.main()
