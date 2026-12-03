"""
battle_screen.py
----------------
A run of battles: your team of files against groups of enemy files.

- Everyone on your team fights at once. Each of your fighters is LINKED to
  one enemy (the lines across the arena); its attacks go to that enemy.
- Rounds, Limbus-style: pick a move for each of your fighters in turn
  (ATTACK, RECRUIT, or USE ITEM). Once they all have one, the round plays
  out: every fighter on both sides acts in Speed order.
- Mana: basic attacks fill the purple meter under the HP bar. When it's
  full, the ATTACK button turns into that file's special skill (VIDEO files
  hit 3 times, PDFs shield the team, installers EXECUTE...). Specials get a
  banner and the file shouts its own line.
- After a win you get gold. Between battles you can open your desktop
  folders: files living there teach skills, sell items, or join for gold.
- 9 battles: every 3rd is a boss, and the 9th is the Recycle Bin. No
  healing between battles except after beating a boss (full heal + revive);
  otherwise it's Heal items and healing skills.
- AUTO plans ATTACK for everyone and plays it out. It stops for decisions
  that are yours: loot, low HP with items, good recruit odds, team changes.

The rules live in combat/engine.py and combat/skills.py. This file only
draws and animates what the rules say happened. desktop_battle.py is the
same screen played on the real desktop with the real icons.
"""

import math
import random

import pygame

from combat import Run, item_description
from combat.engine import AUTO_RECRUIT_PAUSE_PCT, EQUIPMENT_ATK_BONUS, MANA_MAX, TEAM_SIZE
from combat.skills import SKILLS

from .icons import CLASS_COLORS, IconCache

# Colors
BG_COLOR = (20, 24, 35)
PANEL_COLOR = (45, 55, 75)
HOVER_COLOR = (70, 90, 125)
TEXT_COLOR = (255, 255, 255)
SECONDARY_TEXT = (180, 190, 205)
GREEN = (60, 190, 110)
YELLOW = (235, 190, 70)
RED = (210, 75, 75)
BLUE = (110, 170, 255)
MANA_COLOR = (150, 100, 235)
MANA_READY = (255, 205, 80)
DISABLED_COLOR = (34, 40, 54)
DISABLED_TEXT = (110, 118, 135)
AUTO_ON_COLOR = (40, 140, 90)
LOG_BG = (28, 33, 47)
BUBBLE_COLOR = (245, 245, 240)
BUBBLE_TEXT = (25, 28, 36)
DIM = (8, 10, 16, 175)
PROMPT_BUTTON = (74, 96, 136)
PROMPT_BUTTON_HOVER = (98, 126, 176)
RECRUIT_COLOR = (112, 78, 150)
SKILL_BUTTON = (150, 105, 30)
LINK_COLOR = (70, 80, 100)
GAUGE_COLOR = BLUE  # (older name, kept for imports)

ITEM_COLORS = {"Heal": GREEN, "Grenade": RED, "Equipment": BLUE, "Junk": SECONDARY_TEXT}

# Dialogue situations. These match nlg.situations; they're spelled out
# here so the UI doesn't need the NLG installed to run on its own.
ENEMY_INTRO = "enemy_intro"
ATTACK = "attack"
DAMAGE = "damage"
LOW_HEALTH = "low_health"
DODGE = "dodge"
VICTORY = "victory"
DEFEAT = "defeat"
RECRUITMENT_OFFER = "recruitment_offer"
RECRUITMENT_RESPONSE = "recruitment_response"
RECRUITMENT_REFUSAL = "recruitment_refusal"
BOSS_INTRO = "boss_intro"
BOSS_DEFEAT = "boss_defeat"
RECYCLE_BIN_INTRO = "recycle_bin_intro"
RECYCLE_BIN_TAUNT = "recycle_bin_taunt"
RECYCLE_BIN_LOW_HEALTH = "recycle_bin_low_health"
RECYCLE_BIN_DEFEAT = "recycle_bin_defeat"
TEACHER_GREETING = "teacher_greeting"
SHOPKEEPER_GREETING = "shopkeeper_greeting"
FILE_FOR_HIRE_GREETING = "file_for_hire_greeting"
TEAMMATE_LEAVING = "teammate_leaving"
TEAMMATE_LEARN_SKILL = "teammate_learn_skill"
ALLY_KNOCKED_OUT = "ally_knocked_out"

LOW_HEALTH_FRACTION = 0.3
# How often a fighter says something on an ordinary attack / hit, by the
# Settings "Speech" option. Special skills, KOs, recruiting and bosses always talk.
SPEECH_CHATTER = {"lots": 0.75, "some": 0.35, "off": 0.0}
CHATTER = SPEECH_CHATTER["lots"]

DEFAULT_ENEMY = {"name": "enemy_file.exe", "class": "Rogue", "hp": 80, "atk": 12, "speed": 40}

# Layout (window version; desktop_battle.py lays out its own)
SCREEN_W = 900
ICON_SIZE = 64
TEAM_X, ENEMY_X = 300, 600
ARENA_CY, ROW_GAP = 238, 100
INFO_W = 200
LOG_RECT = pygame.Rect(40, 398, 820, 86)
LOG_LINES = 4
SLOT_Y, SLOT_W, SLOT_H = 492, 197, 40
PROMPT_W = 600
PROMPT_CHARS_PER_LINE = 55

# Timing (milliseconds)
INTRO_MS = 1300
PAUSE_MS = 260           # beat between two fighters' moves
WINDUP_MS = 100
IMPACT_MS = 270
RETURN_MS = 560
ACTION_MS = 700
SKILL_WINDUP_MS = 650    # a special skill charges up (banner shows) before it lands
ITEM_ACTION_MS = 900
STATUS_MS = 700          # "stuck in a loop", burn ticks
END_MS = 1000            # after the last enemy falls
BANNER_MS = 1700
BUBBLE_MS = 1700
NUMBER_MS = 950
AUTO_NEXT_MS = 1800
RECRUIT_REACH_MS = 350
RECRUIT_RESULT_AT = 1000
RECRUIT_RETURN_MS = 1300
RECRUIT_ACTION_MS = 1600

PROMPT_TITLE_COLORS = {"lost": RED, "won": GREEN, "between": GREEN, "recruited": GREEN, "farewell": GREEN,
                       "low_hp": YELLOW, "recruit_chance": YELLOW, "team_full": YELLOW, "teach": YELLOW,
                       "folder": YELLOW}


def fit_text(text, font, max_width):
    """Shorten text with '...' until it fits in max_width pixels."""
    if font.size(text)[0] <= max_width:
        return text
    while text and font.size(text + "...")[0] > max_width:
        text = text[:-1]
    return text + "..."


def wrap_text(text, font, max_width):
    """Split text into lines that each fit in max_width pixels."""
    lines, current = [], ""
    for word in text.split():
        candidate = word if not current else current + " " + word
        if font.size(candidate)[0] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = fit_text(word, font, max_width)
    if current:
        lines.append(current)
    return lines


def _ease_out(p):
    return 1 - (1 - p) ** 2


def _ease_in(p):
    return p * p


class BattleScreen:
    prompt_dims_screen = True

    def __init__(self, player, enemy=None, dialogue=None, plan=None, icon_loader=None, rng=None, auto=False,
                 speech="lots", recorder=None):
        """
        player:      the chosen fighter dict (name, class, hp, atk, speed, ...)
        enemy:       a single enemy dict, used when no plan is given
        dialogue:    function(situation, fighter_dict) -> str, or None
        plan:        {"enemies", "loot", "reserve", "folders"} from game.plan_run
        icon_loader: function(icon_path, size) -> Surface, for real file icons
        rng:         random.Random, so tests can make the dice predictable
        auto:        start with AUTO mode on
        speech:      "lots", "some" or "off" (the Settings screen's Speech option)
        recorder:    a storage.RunRecorder that saves this run to the database, or None (Guest: nothing saved)
        """
        self.recorder = recorder
        if plan is None:
            plan = {"enemies": [enemy or DEFAULT_ENEMY], "loot": []}
        self.dialogue = dialogue if speech != "off" else None
        self.chatter = SPEECH_CHATTER.get(speech, CHATTER)
        self.icon_loader = icon_loader
        self.auto = auto
        rng = rng or random.Random()
        self.run = Run(player, plan["enemies"], plan.get("loot"), rng,
                       reserve=plan.get("reserve"), folders=plan.get("folders"))
        self.ui_rng = random.Random(rng.random())  # dialogue/visual randomness, separate from the rules
        self._record("start", self.run)

        self.title_font = pygame.font.SysFont("arial", 26, bold=True)
        self.text_font = pygame.font.SysFont("arial", 20)
        self.small_font = pygame.font.SysFont("arial", 17)
        self.tiny_font = pygame.font.SysFont("arial", 14)
        self.bubble_font = pygame.font.SysFont("arial", 14, bold=True)
        self.number_font = pygame.font.SysFont("arial", 26, bold=True)
        self.big_font = pygame.font.SysFont("arial", 36, bold=True)

        self.quit_button = pygame.Rect(20, 16, 120, 36)
        self.auto_button = pygame.Rect(760, 16, 120, 36)
        self.attack_button = pygame.Rect(150, 542, 190, 52)
        self.recruit_button = pygame.Rect(355, 542, 190, 52)
        self.item_button = pygame.Rect(560, 542, 190, 52)
        self.slot_rects = [pygame.Rect(40 + i * (SLOT_W + 10), SLOT_Y, SLOT_W, SLOT_H) for i in range(4)]
        self.log_rect = LOG_RECT
        self.prompt_center = (SCREEN_W // 2, 300)

        self.log = []
        self.message = ""
        self.icons = IconCache(icon_loader)
        self.prompt = None
        self.flow = []            # steps still to show after a battle (prompts, in order)
        self.choosing_item = False
        self.hover_button = None
        self.result = None
        self.shown_hp, self.shown_mana, self.offsets, self.bubbles = {}, {}, {}, {}
        self.effects = []
        self.banner = None
        self.anim = None
        self._start_battle()

    # ------------------------------------------------------------ handy views
    @property
    def battle(self):
        return self.run.battle

    @property
    def player(self):
        return self.run.player.data

    @property
    def enemy(self):
        return self.battle.enemies[0].data

    @property
    def enemy_hp(self):
        return self.battle.enemies[0].hp

    @property
    def player_hp(self):
        return self.run.player.hp

    def team_shown(self):
        return list(self.run.team)

    def enemies_shown(self):
        return list(self.battle.enemies) if self.battle else []

    def everyone(self):
        return self.team_shown() + self.enemies_shown()

    def is_ally(self, fighter):
        return any(fighter is m for m in self.run.team)

    # ------------------------------------------------------------ layout
    def slot(self, ally, index, count):
        x = TEAM_X if ally else ENEMY_X
        return x, ARENA_CY + (index - (count - 1) / 2) * ROW_GAP

    def home(self, fighter):
        ally = self.is_ally(fighter)
        group = self.team_shown() if ally else self.enemies_shown()
        index = next((i for i, f in enumerate(group) if f is fighter), 0)
        return self.slot(ally, index, len(group))

    def position(self, fighter):
        hx, hy = self.home(fighter)
        dx, dy = self.offsets.get(id(fighter), (0.0, 0.0))
        return hx + dx, hy + dy

    def icon_half(self, fighter):
        return ICON_SIZE // 2

    # ------------------------------------------------------------ helpers
    def say(self, situation, fighter):
        if self.dialogue is None:
            return ""
        try:
            return self.dialogue(situation, fighter) or ""
        except Exception as error:  # a dialogue bug shouldn't crash the battle
            print(f"Dialogue error ({situation}): {error}")
            return ""

    def speak(self, fighter, situation=None, text=None, chance=1.0):
        if self.ui_rng.random() > chance:
            return
        line = text if text is not None else self.say(situation, fighter.data)
        if line:
            self.bubbles[id(fighter)] = {"fighter": fighter, "text": line, "t": 0}

    def add_log(self, text):
        if text:
            self.log.append(text)
            self.log = self.log[-40:]
            self.message = text

    def float_text(self, fighter, text, color, big=False, delay=0):
        x, y = self.home(fighter)
        x += (self.icon_half(fighter) + 34) * (1 if self.is_ally(fighter) else -1)
        self.effects.append({"kind": "text", "text": text, "color": color, "big": big,
                             "x": x, "y": y - 6, "t": -delay, "dur": NUMBER_MS})

    # ------------------------------------------------------------ saving
    def _record(self, method, *args):
        """Save something to the database. A save problem never stops the game: it just stops saving."""
        if self.recorder is None:
            return
        try:
            getattr(self.recorder, method)(*args)
        except Exception as error:
            print(f"Couldn't save this run ({error}). Playing on without saving.")
            self.recorder = None

    def end_record(self):
        """Leaving the battle screen: a run that hasn't been won or lost was quit."""
        self._record("finish_run", self.run, "quit")

    # ------------------------------------------------------------ battle flow
    def _start_battle(self):
        self.run.start_next_battle()
        self._record("start_battle", self.run)
        self.phase = "intro"
        self.timer = INTRO_MS
        self.anim = None
        self.queue = []
        self.chain = []
        self.plans = {}
        self.selected = 0
        self.asked = set()          # AUTO pauses already used this battle
        self.manual_round = False
        self.choosing_item = False
        self.bubbles, self.effects, self.offsets = {}, [], {}
        self.banner = None
        for fighter in self.everyone():
            self.shown_hp[id(fighter)] = float(fighter.hp)
            self.shown_mana[id(fighter)] = 0.0
        names = ", ".join(e.name for e in self.battle.enemies)
        boss = " (FINAL BOSS)" if self.is_final_battle() else " (BOSS)" if self.run.is_boss_battle else ""
        self.add_log(f"Battle {self.run.battle_number} of {self.run.total_battles}: vs {names}{boss}")
        leader = self.battle.enemies[0]
        self.speak(leader, RECYCLE_BIN_INTRO if leader.data.get("final")
                   else BOSS_INTRO if self.run.is_boss_battle else ENEMY_INTRO)

    def planners(self):
        """Your fighters who need a move this round, in order."""
        return [m for m in self.run.team if m.in_battle]

    @property
    def selected_fighter(self):
        planners = self.planners()
        if self.phase != "plan" or not planners:
            return None
        return planners[min(self.selected, len(planners) - 1)]

    def _begin_planning(self):
        if self.battle.over:
            self._battle_over()
            return
        self.phase = "plan"
        self.plans = {}
        self.selected = 0
        self.choosing_item = False
        if self.auto and not self.manual_round and not self._auto_needs_player():
            self._auto_plan()

    def _auto_plan(self):
        for member in self.planners():
            self.plans.setdefault(id(member), "attack")
        self._start_round()

    def _auto_needs_player(self):
        decision = self.run.needs_decision()
        if decision == "low_hp" and "low_hp" not in self.asked:
            self.asked.add("low_hp")
            hurt = min(self.planners(), key=lambda m: m.hp_fraction)
            items = ", ".join(i["name"] for i in self.run.usable_items())
            self._show_prompt("low_hp", "LOW HP",
                              [f"{hurt.name} is down to {hurt.hp}/{hurt.max_hp} HP.", f"You're carrying: {items}",
                               "AUTO is paused. Plan this round yourself, or keep fighting?"],
                              [("PLAN THIS ROUND", "manual_round"), ("KEEP FIGHTING", "auto_round")])
            return True
        if decision == "recruit" and "recruit" not in self.asked:
            self.asked.add("recruit")
            best = max((m for m in self.planners() if self.run.can_recruit(m)),
                       key=lambda m: self.run.recruitment_chance(m).compatibility_pct)
            check = self.run.recruitment_chance(best)
            self._show_prompt("recruit_chance", "GOOD RECRUIT ODDS",
                              [f"{best.name} could recruit {check.enemy} ({check.enemy_hp_pct}% HP left): "
                               f"{check.compatibility_pct}% chance.",
                               self.recruit_formula(check),
                               "AUTO is paused. A refusal costs that move and earns a sure-crit counterattack."],
                              [("TRY RECRUIT", "try_recruit"), ("PLAN MYSELF", "manual_round"),
                               ("KEEP FIGHTING", "auto_round")])
            self.recruit_choice = best
            return True
        return False

    def recruit_formula(self, check):
        why = "; ".join(check.reasons[1:]) or "nothing in common"
        return f"{check.damage_pct}% damage dealt x {check.compatibility:.2f} compatibility ({why})"

    # --- planning a move for the selected fighter
    def plan_move(self, move):
        fighter = self.selected_fighter
        if fighter is None:
            return
        self.plans[id(fighter)] = move
        self.choosing_item = False
        planners = self.planners()
        if all(id(m) in self.plans for m in planners):
            self._start_round()
        else:
            self.selected = next(i for i, m in enumerate(planners) if id(m) not in self.plans)

    def move_label(self, fighter, move):
        if move == "recruit":
            return f"RECRUIT {self.run.recruitment_chance(fighter).compatibility_pct}%"
        if isinstance(move, tuple):
            return move[1].get("role", "ITEM").upper()
        return fighter.skill.name.upper() if fighter.skill_ready else "ATTACK"

    def reserved_items(self):
        return [m[1] for m in self.plans.values() if isinstance(m, tuple)]

    def plannable_items(self):
        reserved = self.reserved_items()
        return [i for i in self.run.usable_items() if not any(i is r for r in reserved)]

    # --- playing out a round
    def _start_round(self):
        self.phase = "pause"
        self.timer = 120
        self.queue = self.battle.turn_order()
        self.add_log(f"-- Round {self.battle.round} --")

    def _next_actor(self):
        if self.chain:
            self._play(self.chain.pop(0))
            return
        if self.battle.over:
            self._battle_over()
            return
        while self.queue:
            fighter = self.queue.pop(0)
            if not fighter.in_battle:
                continue
            move = self.plans.get(id(fighter), "attack") if self.is_ally(fighter) else "attack"
            if isinstance(move, tuple) and not any(move[1] is i for i in self.run.inventory):
                move = "attack"
            action = self.run.act(fighter, move)
            if action is not None:
                self._play(action)
                return
        # Round over: burns tick, then plan the next one
        self.chain = self.battle.end_round()
        self.manual_round = False
        if self.chain:
            self._play(self.chain.pop(0))
        else:
            self._begin_planning()

    def _play(self, action):
        self.phase = "acting"
        snapshot = {id(f): f.hp for f in self.everyone()}
        self.anim = {"action": action, "t": 0, "impact_done": False, "hp_before": snapshot,
                     "mana_before": {id(f): self.shown_mana.get(id(f), 0) for f in self.everyone()}}
        actor = action.actor
        if action.kind == "skill":
            self.anim["windup"] = SKILL_WINDUP_MS
            self.banner = {"title": action.skill.name.upper(), "sub": f"{actor.name}: \"{action.callout}\"",
                           "t": 0, "ally": self.is_ally(actor)}
            self.speak(actor, text=action.callout)
            self.add_log(f"SPECIAL - {actor.name}: \"{action.callout}\"")
        elif action.kind == "attack":
            self.speak(actor, RECYCLE_BIN_TAUNT if actor.data.get("final") else ATTACK, chance=self.chatter)
        elif action.kind in ("recruit", "refused"):
            self.speak(actor, RECRUITMENT_OFFER)
            self.add_log(f"{actor.name} asks {action.target.name} to join "
                         f"({action.check.compatibility_pct}%: {action.check.damage_pct}% dmg x "
                         f"{action.check.compatibility:.2f})")

    def _impact(self):
        action = self.anim["action"]
        actor = action.actor
        self._record("action", action)
        if action.kind in ("recruit", "refused"):
            self.add_log(action.message)
            if action.kind == "recruit":
                self.speak(action.target, RECRUITMENT_RESPONSE)
            else:
                self.add_log(f"{action.target.name} is insulted - it swings at {actor.name} with a sure crit!")
                self.speak(action.target, RECRUITMENT_REFUSAL)
            return
        if action.kind == "stunned":
            self.float_text(actor, "STUCK!", MANA_COLOR, big=True)
            self.add_log(action.message)
            return
        self.add_log(action.message)
        for i, hit in enumerate(action.hits):
            delay = i * 140 if action.kind == "skill" and action.skill.effect == "multi" else 0
            self._show_hit(hit, delay)
        self.anim["hit_t"] = self.anim["t"]
        primary = next((h for h in action.hits if h.kind in ("hit", "crit")), None)
        if primary is not None and primary.target.alive and action.kind != "burn":
            if primary.target.hp_fraction <= LOW_HEALTH_FRACTION:
                final = primary.target.data.get("final")
                self.speak(primary.target, RECYCLE_BIN_LOW_HEALTH if final else LOW_HEALTH,
                           chance=1.0 if final else max(self.chatter, 0.6))
            else:
                self.speak(primary.target, DAMAGE, chance=self.chatter)

    def _show_hit(self, hit, delay=0):
        target = hit.target
        if hit.kind == "dodge":
            self.float_text(target, "MISS", SECONDARY_TEXT, delay=delay)
            self.speak(target, DODGE, chance=max(self.chatter, 0.5))
        elif hit.kind == "miss":
            self.float_text(target, "BLINDED - MISS", SECONDARY_TEXT, delay=delay)
        elif hit.kind == "heal":
            if hit.amount:
                self.float_text(target, f"+{hit.amount}", GREEN, big=True, delay=delay)
            self._glow(target)
        elif hit.kind == "shield":
            self.float_text(target, f"+{hit.amount} SHIELD", BLUE, delay=delay)
            self._glow(target, BLUE)
        elif hit.kind == "status":
            self.float_text(target, hit.note, YELLOW, delay=delay)
            self._glow(target, YELLOW)
        else:
            text = f"CRIT -{hit.amount}" if hit.kind == "crit" else f"-{hit.amount}"
            if hit.absorbed:
                text += f" ({hit.absorbed} blocked)"
            color = YELLOW if hit.kind == "crit" else RED
            if hit.note and hit.note != "BURN":
                text += f" {hit.note}"
            self.float_text(target, text, color, big=hit.kind == "crit", delay=delay)
            if hit.knocked_out:
                self.add_log(f"{target.name} is knocked out!")
                self.speak(target, RECYCLE_BIN_DEFEAT if target.data.get("final")
                           else BOSS_DEFEAT if target.is_boss else DEFEAT)
                if self.is_ally(target):  # a teammate reacts to losing one of their own
                    friend = next((m for m in self.run.team if m.in_battle and m is not target), None)
                    if friend is not None:
                        self.speak(friend, ALLY_KNOCKED_OUT)

    def _glow(self, fighter, color=GREEN):
        x, y = self.home(fighter)
        self.effects.append({"kind": "glow", "x": x, "y": y, "t": 0, "dur": 600, "color": color})

    def _finish_action(self):
        action = self.anim["action"]
        self.anim = None
        self.offsets = {}
        if action.kind == "refused":  # the insulted enemy hits back right away
            counter = self.battle.counterattack(action.target, action.actor)
            if counter is not None:
                self.chain.insert(0, counter)
        self.phase = "pause"
        self.timer = PAUSE_MS

    def _battle_over(self):
        self.phase = "ending"
        self.timer = END_MS
        if self.battle.won:
            winner = next((m for m in self.run.team if m.alive), None)
            if winner is not None:
                self.speak(winner, VICTORY)

    def _after_battle(self):
        self.flow = []
        if self.battle.lost:
            self._record("finish_battle", self.run, False)
            fallen = "Your whole team was knocked out" if len(self.run.team) > 1 else f"{self.run.team[0].name} fell"
            self._show_prompt("lost", "GAME OVER",
                              [f"{fallen} in battle {self.run.battle_number} of {self.run.total_battles}.",
                               "(The real files are untouched. Nothing on your desktop changed.)"],
                              [("TRY AGAIN", "retry"), ("MAIN MENU", "menu")])
            return
        result = self.run.finish_battle()
        self._record("finish_battle", self.run, True)
        self.reward_shown = False
        self.boss_healed = result["healed"]
        self.add_log(f"Won {result['gold']} gold! (You have {self.run.gold}.)")
        if result["healed"]:
            self.add_log("Boss beaten! Your whole team is healed and back on its feet.")
            for member in self.run.team:
                self._glow(member)
        self.flow = [self._next_joiner, self._drop_loot, self._between]
        self._continue()

    def _continue(self):
        """Run the next queued post-battle step."""
        self._record("sync", self.run)
        self.prompt = None
        if self.flow:
            self.flow.pop(0)()

    def _next_joiner(self):
        recruit = self.run.next_joiner()
        if recruit is None:
            self._continue()
            return
        self.flow.insert(0, self._next_joiner)  # then check for another one
        if self.run.pending_recruit is not None:
            self._team_full()
        else:
            self._show_prompt("recruited", "JOINED YOUR TEAM!",
                              [f"{recruit.name} ({recruit.fighter_class}) joins with {recruit.hp}/{recruit.max_hp} HP.",
                               f"Special skill: {recruit.skill.name} - {recruit.skill.description}.",
                               f"Team: {len(self.run.team)}/{TEAM_SIZE}"],
                              [("CONTINUE", "continue")], auto_ms=AUTO_NEXT_MS)

    def _team_full(self):
        new = self.run.pending_recruit
        lines = [f"{new.name} wants in, but your team is full. Let someone go? "
                 "They often leave an item or teach one of you their skill."]
        buttons = []
        for member in self.run.releasable():
            state = f"{member.hp}/{member.max_hp} HP" if member.alive else "KO"
            lines.append(f"{member.name}: {member.fighter_class}, {member.skill.name}, {state}")
            buttons.append((member.name, f"release:{self.run.team.index(member)}"))
        lines.append(f"New: {new.name}: {new.fighter_class}, {new.skill.name}, {new.hp}/{new.max_hp} HP")
        buttons.append(("KEEP MY TEAM", "keep_team"))
        if self.auto:
            lines.append("AUTO is paused - this one's your call.")
        self._show_prompt("team_full", "TEAM FULL - WHO GOES?", lines, buttons)

    def _release(self, index):
        member = self.run.team[index]
        joining = self.run.pending_recruit.name
        goodbye = self.say(TEAMMATE_LEAVING, member.data)
        gift = self.run.release(member)
        self.on_release(member)
        if goodbye:
            self.add_log(f'{member.name}: "{goodbye}"')
        self.add_log(f"{member.name} left the team; {joining} joined.")
        self.add_log(gift["text"])
        if gift["kind"] == "skill":
            self._offer_teach(gift["skill"], f"{member.name}'s parting gift", price=0)
            return
        title = "PARTING GIFT!" if gift["kind"] == "item" else "TEAMMATE LEFT"
        self._show_prompt("farewell", title,
                          [f"{member.name} left the team to make room for {joining}."]
                          + ([f'"{goodbye}"'] if goodbye else []) + [gift["text"]],
                          [("CONTINUE", "continue")], auto_ms=AUTO_NEXT_MS + 600)

    def on_release(self, member):
        """Hook: desktop mode sends the real icon home."""

    def _offer_teach(self, skill_key, source, price=0, resident=None):
        skill = SKILLS[skill_key]
        self.teaching = {"skill": skill_key, "resident": resident}
        lines = [f"{source}: {skill.name} - {skill.description}.",
                 "Who learns it? It replaces that fighter's special skill." + (f" Costs {price}g." if price else "")]
        buttons = []
        for i, member in enumerate(self.run.team):
            lines.append(f"{member.name}: now has {member.skill.name}")
            buttons.append((member.name, f"teach:{i}"))
        buttons.append(("NOT NOW", "no_teach"))
        self._show_prompt("teach", f"LEARN {skill.name.upper()}?", lines, buttons)

    def _drop_loot(self):
        knocked_out = [e for e in self.battle.enemies if not e.alive]
        item = self.run.drop_loot() if knocked_out else None
        if not item:
            self._continue()
            return
        self.pending_loot = item
        role = item.get("role", "")
        lines = [f"{knocked_out[0].name} dropped {item['name']}",
                 f"{role}: {item.get('description') or item_description(item)}"]
        buttons = [("TAKE", "take"), ("LEAVE", "leave")]
        if role != "Equipment" and self.run.inventory_full:
            lines.append("Your inventory is full (4 items).")
            buttons = [("TAKE", None), ("LEAVE", "leave")]
        if self.auto:
            lines.append("AUTO is paused - this one's your call.")
        self._show_prompt("loot", "LOOT DROPPED", lines, buttons)

    def _between(self):
        run = self.run
        if not run.has_next_battle:
            self._record("finish_run", run, "won")
            team = ", ".join(m.name for m in run.team if m.alive)
            self._show_prompt("won", "RECYCLE BIN EMPTIED!",
                              [f"Your team beat all {run.total_battles} battles, Recycle Bin included, "
                               f"with {run.gold} gold left.",
                               f"Still standing: {team}."],
                              [("NEW RUN", "retry"), ("MAIN MENU", "menu")])
            return
        nxt = run.enemies[run.index + 1]
        first_look = not getattr(self, "reward_shown", True)
        gold = f"+{run.last_reward} gold (you have {run.gold})." if first_look else f"You have {run.gold} gold."
        self.reward_shown = True
        if nxt.get("final"):
            upcoming = f"Next: battle {run.battle_number + 1} of {run.total_battles} - THE RECYCLE BIN. Final boss!"
        elif nxt.get("boss"):
            upcoming = (f"Next: battle {run.battle_number + 1} of {run.total_battles} - BOSS: {nxt['name']}. "
                        "Beat it and your team is fully healed.")
        else:
            until = next((i for i in range(run.index + 1, len(run.enemies)) if run.enemies[i].get("boss")), None)
            upcoming = (f"Next: battle {run.battle_number + 1} of {run.total_battles}, led by {nxt['name']}. "
                        f"Boss in {until - run.index} battle{'s' if until - run.index > 1 else ''}."
                        if until is not None else f"Next: battle {run.battle_number + 1}.")
        healed = first_look and getattr(self, "boss_healed", False)
        hp = ", ".join(f"{m.name} {m.hp}/{m.max_hp}" if m.alive else f"{m.name} KO" for m in run.team)
        lines = [gold, upcoming,
                 ("Boss beaten: your whole team is healed and back on its feet! " if healed else
                  "No healing between battles - only Heal items and healing skills. ") + f"Team: {hp}."]
        buttons = [("NEXT BATTLE", "next")]
        folders = sorted((f for f in run.folders if f.open_residents), key=lambda f: -len(f.open_residents))[:2]
        for folder in folders:
            buttons.append((f"OPEN {folder.name}", f"folder:{run.folders.index(folder)}"))
        if folders:
            lines.append("Folders hold friendly files: skill teachers, shops, and fighters for hire.")
        self._show_prompt("between", "BOSS DEFEATED!" if healed else "VICTORY!", lines, buttons, auto_ms=AUTO_NEXT_MS)

    # --- folders
    def _open_folder(self, index):
        folder = self.run.folders[index]
        self.folder_index = index
        rows = []
        for i, resident in enumerate(folder.residents):
            data = resident.data
            if resident.kind == "shop":
                subtitle = f"Sells: {data.get('role')} - {data.get('description') or item_description(data)}"
                label = "BUY"
            elif resident.kind == "teacher":
                subtitle = f"Teaches {resident.skill.name}: {resident.skill.description}"
                label = "LEARN"
            else:
                subtitle = (f"For hire: {data.get('class')}, HP {data.get('hp')}, ATK {data.get('atk')}, "
                            f"SPD {data.get('speed')} - {resident.skill.name}")
                label = "HIRE"
            if resident.sold:
                action, label = None, "DONE"
            else:
                label = f"{label} {resident.price}g"
                blocked = not self.run.can_afford(resident) or (
                    resident.kind == "shop" and data.get("role") != "Equipment" and self.run.inventory_full)
                action = None if blocked else f"{resident.kind}:{i}"
            rows.append((data, data.get("name", "?"), subtitle, label, action))
        greeter = next((r for r in folder.residents if not r.sold), None)
        lines = [f"Gold: {self.run.gold}. Nobody in here wants to fight."]
        if greeter is not None:
            if getattr(self, "greeted", None) is not greeter:  # a new line only when someone new greets you
                situation = {"teacher": TEACHER_GREETING, "shop": SHOPKEEPER_GREETING}.get(
                    greeter.kind, FILE_FOR_HIRE_GREETING)
                self.greeted, self.greeting = greeter, self.say(situation, greeter.data)
            if self.greeting:
                lines.append(f'{greeter.name}: "{self.greeting}"')
        self._show_prompt("folder", f"FOLDER: {folder.name}", lines,
                          [("LEAVE FOLDER", "leave_folder")], rows=rows)

    def _folder_action(self, kind, i):
        folder = self.run.folders[self.folder_index]
        resident = folder.residents[i]
        back = lambda: self._open_folder(self.folder_index)
        if kind == "shop":
            self.add_log(self.run.buy_item(resident))
            back()
        elif kind == "teacher":
            self.flow.insert(0, back)
            self._offer_teach(resident.skill.key, f"{resident.name} offers to teach you",
                              price=resident.price, resident=resident)
        else:
            self.flow.insert(0, back)
            joined = self.run.hire(resident)
            self.add_log(f"Hired {resident.name} for {resident.price}g.")
            if self.run.pending_recruit is not None:
                self._team_full()
            else:
                self._show_prompt("recruited", "HIRED!",
                                  [f"{joined.name} ({joined.fighter_class}) joins your team.",
                                   f"Special skill: {joined.skill.name} - {joined.skill.description}."],
                                  [("CONTINUE", "continue")])

    # ------------------------------------------------------------ prompts
    def _show_prompt(self, kind, title, lines, buttons, auto_ms=None, rows=None):
        rows = rows or []
        width = 660 if rows else PROMPT_W
        wrapped = sum(1 + len(line) // PROMPT_CHARS_PER_LINE for line in lines)
        height = 72 + wrapped * 24 + (len(rows) * 46 + 10 if rows else 0) + 88
        panel = pygame.Rect(0, 0, width, height)
        panel.center = self.prompt_center
        n = len(buttons)
        bw = 200 if n <= 2 else min(180, (width - 40 - (n - 1) * 12) // n)
        gap = 20 if n <= 2 else 12
        total = n * bw + (n - 1) * gap
        x0 = panel.centerx - total // 2
        by = panel.bottom - 72
        rects = [(label, action, pygame.Rect(x0 + i * (bw + gap), by, bw, 50))
                 for i, (label, action) in enumerate(buttons)]
        row_y = panel.y + 72 + wrapped * 24 + 6
        row_rects = []
        for j, (data, name, subtitle, label, action) in enumerate(rows):
            rect = pygame.Rect(panel.right - 160, row_y + j * 46 + 4, 140, 36)
            row_rects.append((data, name, subtitle, label, action, rect))
            rects.append((label, action, rect))
        self.prompt = {"kind": kind, "title": title, "lines": lines, "t": 0, "auto_ms": auto_ms,
                       "buttons": rects, "rows": row_rects, "panel": panel, "row_y": row_y}
        self.phase = "prompt"

    def _prompt_action(self, action):
        kind = self.prompt["kind"]
        self.prompt = None
        if action == "continue":
            self._continue()
        elif action.startswith("release:"):
            self._release(int(action.split(":")[1]))
        elif action == "keep_team":
            self.add_log(f"You kept your team. {self.run.keep_team()} wanders off.")
            self._continue()
        elif action.startswith("teach:"):
            member = self.run.team[int(action.split(":")[1])]
            resident = self.teaching["resident"]
            if resident is not None:
                self.add_log(self.run.learn_from(resident, member))
            else:
                self.add_log(self.run.teach(member, self.teaching["skill"]))
            cheer = self.say(TEAMMATE_LEARN_SKILL, member.data)
            if cheer:
                self.add_log(f'{member.name}: "{cheer}"')
                self.speak(member, text=cheer)
            self._continue()
        elif action == "no_teach":
            self._continue()
        elif action == "take":
            self.add_log(self.run.take(self.pending_loot))
            self._continue()
        elif action == "leave":
            self.add_log(f"Left {self.pending_loot['name']} behind.")
            self._continue()
        elif action == "next":
            self._start_battle()
        elif action.startswith("folder:"):
            self.flow = [self._between]
            self._open_folder(int(action.split(":")[1]))
        elif action == "leave_folder":
            self._continue()
        elif action.split(":")[0] in ("shop", "teacher", "hire"):
            kind_, i = action.split(":")
            self._folder_action(kind_, int(i))
        elif action == "try_recruit":
            for member in self.planners():
                self.plans[id(member)] = "recruit" if member is self.recruit_choice else "attack"
            self._start_round()
        elif action == "manual_round":
            self.manual_round = True
            self.phase = "plan"
        elif action == "auto_round":
            self.phase = "plan"
            self._auto_plan()
        elif action == "retry":
            self.result = True
        elif action == "menu":
            self.result = "menu"
        return kind

    # ------------------------------------------------------------ the game loop hooks
    def attack(self):
        """Your first fighter attacks right now, without animation (handy for tests). Returns the Action."""
        if self.battle.over:
            return None
        action = self.run.act(self.run.player, "attack")
        if action is not None:
            self.anim = {"action": action, "t": 0, "impact_done": True, "hp_before": {}, "mana_before": {}}
            self._impact()
            self.anim = None
        return action

    def update(self, dt):
        """Advance animations and the round flow by dt milliseconds."""
        holding = self.anim is not None and not self.anim["impact_done"]
        blend = 1 - math.exp(-dt / 110)
        for fighter in self.everyone():
            key = id(fighter)
            real = self.anim["hp_before"].get(key, fighter.hp) if holding else fighter.hp
            shown = self.shown_hp.get(key, float(real))
            shown += (real - shown) * blend
            self.shown_hp[key] = real if abs(real - shown) < 0.3 else shown
            mana = self.anim["mana_before"].get(key, fighter.mana) if holding else fighter.mana
            self.shown_mana[key] = self.shown_mana.get(key, 0.0) + (mana - self.shown_mana.get(key, 0.0)) * blend

        for bubble in self.bubbles.values():
            bubble["t"] += dt
        self.bubbles = {k: b for k, b in self.bubbles.items() if b["t"] < BUBBLE_MS}
        for effect in self.effects:
            effect["t"] += dt
        self.effects = [e for e in self.effects if e["t"] < e["dur"]]
        if self.banner:
            self.banner["t"] += dt
            if self.banner["t"] > BANNER_MS:
                self.banner = None

        if self.phase == "intro":
            self.timer -= dt
            if self.timer <= 0:
                self._begin_planning()
        elif self.phase == "plan":
            if self.auto and not self.manual_round and self.prompt is None and not self.choosing_item:
                self._auto_plan()
        elif self.phase == "pause":
            self.timer -= dt
            if self.timer <= 0:
                self._next_actor()
        elif self.phase == "acting":
            self._update_action(dt)
        elif self.phase == "ending":
            self.timer -= dt
            if self.timer <= 0:
                self._after_battle()
        elif self.phase == "prompt" and self.prompt:
            self.prompt["t"] += dt
            if self.auto and self.prompt["auto_ms"] and self.prompt["t"] >= self.prompt["auto_ms"]:
                self._prompt_action(self.prompt["buttons"][0][1])

    def _lunge(self, actor, target, t, start=0):
        """Offsets for the actor sliding at its target and back (t in ms since the lunge started)."""
        ax, ay = self.home(actor)
        tx, ty = self.home(target)
        dist = max(1.0, math.hypot(tx - ax, ty - ay))
        ux, uy = (tx - ax) / dist, (ty - ay) / dist
        travel = max(0.0, dist - self.icon_half(actor) - self.icon_half(target) - 6)
        t -= start
        if t < 0:
            d = 0.0
        elif t < WINDUP_MS:
            d = -16 * _ease_out(t / WINDUP_MS)
        elif t < IMPACT_MS:
            d = -16 + (travel + 16) * _ease_in((t - WINDUP_MS) / (IMPACT_MS - WINDUP_MS))
        elif t < RETURN_MS:
            d = travel * (1 - _ease_out((t - IMPACT_MS) / (RETURN_MS - IMPACT_MS)))
        else:
            d = 0.0
        lift = -10 * math.sin(math.pi * min(1, max(0, t) / RETURN_MS))
        return [ux * d, uy * d + lift], (ux, uy)

    def _update_action(self, dt):
        anim = self.anim
        anim["t"] += dt
        t = anim["t"]
        action = anim["action"]
        actor, target = action.actor, action.target
        kind = action.kind
        end = ACTION_MS

        if kind in ("recruit", "refused"):
            end = RECRUIT_ACTION_MS
            ax, ay = self.home(actor)
            tx, ty = self.home(target)
            reach = 0.25 * (1 if t < RECRUIT_RESULT_AT else
                            max(0, 1 - (t - RECRUIT_RESULT_AT) / (RECRUIT_RETURN_MS - RECRUIT_RESULT_AT)))
            reach *= _ease_out(min(1, t / RECRUIT_REACH_MS))
            self.offsets[id(actor)] = [(tx - ax) * reach, (ty - ay) * reach]
            if t >= RECRUIT_RESULT_AT and not anim["impact_done"]:
                anim["impact_done"] = True
                self._impact()
            since = t - RECRUIT_RESULT_AT
            if 0 <= since <= 450:
                fade = 1 - since / 450
                self.offsets[id(target)] = ([0.0, -24 * abs(math.sin(since / 75)) * fade] if kind == "recruit"
                                            else [math.sin(since / 35) * 10 * fade, 0.0])
            else:
                self.offsets.pop(id(target), None)

        elif kind in ("stunned", "burn"):
            end = STATUS_MS
            if not anim["impact_done"]:
                anim["impact_done"] = True
                self._impact()
            self.offsets[id(actor)] = [math.sin(t / 30) * 5 * max(0, 1 - t / STATUS_MS), 0.0]

        elif kind == "item":
            end = ITEM_ACTION_MS
            grenade = action.item.get("role") == "Grenade"
            impact_at = 450 if grenade else 250
            if grenade and t < impact_at:
                p = t / impact_at
                (x0, y0), (x1, y1) = self.home(actor), self.home(target)
                anim["projectile"] = (x0 + (x1 - x0) * p, y0 - 120 * math.sin(math.pi * p) + (y1 - y0) * p)
            else:
                anim["projectile"] = None
            if t >= impact_at and not anim["impact_done"]:
                anim["impact_done"] = True
                if grenade:
                    x, y = self.home(target)
                    self.effects.append({"kind": "blast", "x": x, "y": y, "t": 0, "dur": 380})
                self._impact()

        else:  # attack or skill
            windup = anim.get("windup", 0)
            effect = action.skill.effect if action.skill else ""
            end = windup + ACTION_MS + (150 if action.skill else 0)
            if t < windup:  # charging up: the file pulses in place
                self.offsets[id(actor)] = [0.0, -8 * abs(math.sin(t / 90))]
                if self.ui_rng.random() < 0.25:
                    x, y = self.position(actor)
                    self.effects.append({"kind": "spark", "x": x + self.ui_rng.uniform(-30, 30),
                                         "y": y + self.ui_rng.uniform(-30, 30), "t": 0, "dur": 300})
            elif effect in ("heal_team", "shield", "rally"):
                self.offsets[id(actor)] = [0.0, -18 * math.sin(math.pi * min(1, (t - windup) / 400))]
                if not anim["impact_done"] and t >= windup + 200:
                    anim["impact_done"] = True
                    self._impact()
            else:
                if effect == "aoe":  # leap to the middle and hit everyone
                    ax, ay = self.home(actor)
                    mid_x = (TEAM_X + ENEMY_X) / 2 if not hasattr(self, "arena_mid") else self.arena_mid[0]
                    mid_y = ay if not hasattr(self, "arena_mid") else self.arena_mid[1]
                    p = (t - windup)
                    out = _ease_in(min(1, p / IMPACT_MS)) if p < IMPACT_MS else \
                        1 - _ease_out(min(1, (p - IMPACT_MS) / (RETURN_MS - IMPACT_MS)))
                    self.offsets[id(actor)] = [(mid_x - ax) * out, (mid_y - ay) * out - 20 * out]
                    direction = (1 if self.is_ally(actor) else -1, 0)
                else:
                    self.offsets[id(actor)], direction = self._lunge(actor, target, t, start=windup)
                if t >= windup + IMPACT_MS and not anim["impact_done"]:
                    anim["impact_done"] = True
                    self._impact()
                    if effect == "aoe":
                        for hit in action.hits:
                            x, y = self.home(hit.target)
                            self.effects.append({"kind": "blast", "x": x, "y": y, "t": 0, "dur": 380})
                since = t - windup - IMPACT_MS
                for hit in action.hits:
                    if hit.target is actor:
                        continue
                    key = id(hit.target)
                    if hit.kind == "dodge" and -80 <= since <= 260:
                        p = (since + 80) / 340
                        self.offsets[key] = [direction[0] * 30 * math.sin(math.pi * p), -34 * math.sin(math.pi * p)]
                    elif hit.kind in ("hit", "crit") and 0 <= since <= 320:
                        decay = 1 - since / 320
                        push = 20 if hit.kind == "crit" or action.skill else 12
                        self.offsets[key] = [direction[0] * push * decay + math.sin(since * 0.09) * 6 * decay,
                                             direction[1] * push * decay]
                    elif since > 320:
                        self.offsets.pop(key, None)

        if t >= end:
            self._finish_action()

    def handle_event(self, event):
        """Returns True to go back to character select, "menu" for the main menu, else False."""
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_a:
                self.toggle_auto()
            elif self.phase == "plan" and not self.prompt:
                if event.key == pygame.K_SPACE:
                    self.plan_move("attack")
                elif event.key == pygame.K_r and self.run.can_recruit(self.selected_fighter):
                    self.plan_move("recruit")
                elif event.key == pygame.K_ESCAPE:
                    self.choosing_item = False
            return self._take_result()

        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return False
        pos = event.pos
        if self.prompt:
            for label, action, rect in self.prompt["buttons"]:
                if action and rect.collidepoint(pos):
                    self._prompt_action(action)
                    break
            return self._take_result()

        if self.auto_button.collidepoint(pos):
            self.toggle_auto()
        elif self.quit_button.collidepoint(pos):
            return True
        elif self.phase == "plan":
            fighter = self.selected_fighter
            if self.choosing_item:
                for item, rect in zip(self.run.inventory, self.slot_rects):
                    if rect.collidepoint(pos) and any(item is i for i in self.plannable_items()):
                        self.plan_move(("item", item))
                        return False
                if self.item_button.collidepoint(pos):
                    self.choosing_item = False
            elif self.attack_button.collidepoint(pos):
                self.plan_move("attack")
            elif self.recruit_button.collidepoint(pos) and self.run.can_recruit(fighter):
                self.plan_move("recruit")
            elif self.item_button.collidepoint(pos) and self.plannable_items():
                self.choosing_item = True
            else:  # click one of your fighters to (re)plan it
                for i, member in enumerate(self.planners()):
                    x, y = self.position(member)
                    if abs(pos[0] - x) < self.icon_half(member) + 6 and abs(pos[1] - y) < self.icon_half(member) + 6:
                        self.selected = i
                        self.plans.pop(id(member), None)
        return self._take_result()

    def _take_result(self):
        result, self.result = self.result, None
        return result or False

    def toggle_auto(self):
        self.auto = not self.auto
        self.manual_round = False
        self.add_log("AUTO on - sit back and watch." if self.auto else "AUTO off - you plan every round.")

    # ------------------------------------------------------------ drawing
    def draw_text(self, screen, text, font, color, center, max_width=None):
        if max_width is not None:
            text = fit_text(text, font, max_width)
        rendered = font.render(text, True, color)
        screen.blit(rendered, rendered.get_rect(center=(int(center[0]), int(center[1]))))

    def draw_bar(self, screen, x, y, w, h, fraction, color, back=PANEL_COLOR):
        pygame.draw.rect(screen, back, (x, y, w, h), border_radius=h // 2)
        fraction = max(0.0, min(1.0, fraction))
        if fraction > 0:
            pygame.draw.rect(screen, color, (x, y, max(h, int(w * fraction)), h), border_radius=h // 2)

    def draw_hp_bar(self, screen, x, y, current_hp, max_hp, w=INFO_W, h=18):
        frac = max(0, min(1, current_hp / max_hp))
        color = GREEN if frac > 0.5 else YELLOW if frac > 0.25 else RED
        self.draw_bar(screen, x, y, w, h, frac, color)
        self.draw_text(screen, f"{round(current_hp)}/{max_hp} HP", self.tiny_font, TEXT_COLOR, (x + w // 2, y + h // 2))

    def draw_button(self, screen, rect, label, mouse_pos, enabled=True, color=None, font=None):
        if not enabled:
            fill, text_color = DISABLED_COLOR, DISABLED_TEXT
        else:
            fill = color or PANEL_COLOR
            if rect.collidepoint(mouse_pos):
                fill = tuple(min(255, c + 30) for c in fill)
            text_color = TEXT_COLOR
        pygame.draw.rect(screen, fill, rect, border_radius=10)
        self.draw_text(screen, label, font or self.text_font, text_color, rect.center, max_width=rect.width - 8)

    def icon_for(self, fighter_data, size=ICON_SIZE):
        return self.icons.get(fighter_data, size)

    def draw(self, screen):
        mouse_pos = pygame.mouse.get_pos()
        screen.fill(BG_COLOR)
        self._draw_header(screen, mouse_pos)
        self._draw_arena(screen)
        self._draw_log(screen, self.log_rect, LOG_LINES)
        self._draw_inventory(screen, mouse_pos)
        self.draw_action_buttons(screen, mouse_pos)
        text, color = self._status()
        if text:
            self.draw_text(screen, text, self.small_font, color, (SCREEN_W // 2, 620), max_width=860)
        self.draw_text(screen, "SPACE attack/skill    R recruit    A auto    ESC cancel    click a fighter to re-plan",
                       self.tiny_font, DISABLED_TEXT, (SCREEN_W // 2, 680))
        if self.prompt:
            self._draw_prompt(screen, mouse_pos)

    def is_final_battle(self):
        return bool(self.run.enemies[self.run.index].get("final"))

    def battle_title(self):
        boss = self.run.is_boss_battle
        kind = "FINAL BOSS " if self.is_final_battle() else "BOSS " if boss else ""
        return (f"{kind}BATTLE {self.run.battle_number}/{self.run.total_battles}"
                f"  -  ROUND {self.battle.round}"), boss

    def _draw_header(self, screen, mouse_pos):
        title, boss = self.battle_title()
        self.draw_text(screen, title, self.title_font, RED if boss else TEXT_COLOR, (SCREEN_W // 2, 34))
        self.draw_text(screen, f"GOLD {self.run.gold}", self.small_font, YELLOW, (200, 34))
        self.draw_button(screen, self.quit_button, "QUIT RUN", mouse_pos)
        self.draw_button(screen, self.auto_button, "AUTO: ON" if self.auto else "AUTO: OFF", mouse_pos,
                         color=AUTO_ON_COLOR if self.auto else None)

    def _draw_arena(self, screen):
        self._draw_links(screen)
        order = self.everyone()
        if self.anim:  # the one moving is drawn on top
            order.sort(key=lambda f: f is self.anim["action"].actor)
        for fighter in order:
            self._draw_fighter(screen, fighter)
        if self.anim and self.anim.get("projectile"):
            px, py = self.anim["projectile"]
            pygame.draw.circle(screen, RED, (int(px), int(py)), 10)
            pygame.draw.circle(screen, YELLOW, (int(px) + 4, int(py) - 4), 4)
        self.draw_roll(screen)
        for effect in self.effects:
            self._draw_effect(screen, effect)
        for bubble in self.bubbles.values():
            self._draw_bubble(screen, bubble)
        self._draw_banner(screen)

    def _draw_links(self, screen):
        """A line from each of your fighters to the enemy it's linked to."""
        selected = self.selected_fighter
        for member in self.run.team:
            if not member.in_battle:
                continue
            target = self.battle.target_of(member)
            if target is None:
                continue
            (x0, y0), (x1, y1) = self.home(member), self.home(target)
            x0 += self.icon_half(member) + 4
            x1 -= self.icon_half(target) + 4
            color = YELLOW if member is selected else LINK_COLOR
            pygame.draw.line(screen, color, (int(x0), int(y0)), (int(x1), int(y1)), 3 if member is selected else 2)
            pygame.draw.circle(screen, color, (int(x1), int(y1)), 4)

    def fighter_label(self, fighter):
        if fighter.is_player:
            role = "YOU" if fighter is self.run.team[0] else "ALLY"
        else:
            role = "FINAL BOSS" if fighter.data.get("final") else "BOSS" if fighter.is_boss else "ENEMY"
        return f"{role} - {fighter.fighter_class} - {fighter.skill.name}"

    def stats_line(self, fighter):
        stats = f"ATK {fighter.power}  SPD {fighter.speed}"
        if fighter.shield:
            stats += f"  SHIELD {fighter.shield}"
        if fighter.stunned:
            stats += "  STUCK"
        if fighter.burn_rounds:
            stats += "  BURNING"
        if fighter.blinded:
            stats += "  BLINDED"
        if not fighter.is_player and fighter.in_battle and self.run.player.alive:
            stats += f"  COMPAT x{self._compat_shown(fighter):.2f}"
        return stats

    def _compat_shown(self, enemy):
        if self.anim and self.anim["action"].kind in ("recruit", "refused") and self.anim["action"].target is enemy:
            return self.anim["action"].check.compatibility  # no spoilers mid-roll
        recruiter = next((m for m in self.run.team if m.in_battle and self.battle.target_of(m) is enemy),
                         self.run.player)
        from combat import compatibility
        return compatibility(recruiter, enemy)[0]

    def _ko_drop(self, fighter):
        return 14 if not fighter.alive and self.shown_hp.get(id(fighter), 0) < 0.5 else 0

    def _draw_fighter(self, screen, fighter):
        x, y = self.position(fighter)
        hx, hy = self.home(fighter)
        icon = self.icon_for(fighter.data)
        drop = self._ko_drop(fighter)
        rect = icon.get_rect(center=(int(x), int(y + drop)))
        if fighter.recruited:  # it's on its way to your team
            faded = icon.copy()
            faded.set_alpha(110)
            screen.blit(faded, rect)
            self.draw_text(screen, "JOINING", self.small_font, GREEN, rect.center)
        else:
            screen.blit(icon, rect)
        if drop:
            shade = pygame.Surface(icon.get_size(), pygame.SRCALPHA)
            shade.fill((10, 12, 18, 150))
            screen.blit(shade, rect)
            self.draw_text(screen, "KO", self.number_font, RED, rect.center)
        if self._flashing(fighter):
            flash = pygame.Surface(icon.get_size(), pygame.SRCALPHA)
            flash.fill((255, 255, 255, 120))
            screen.blit(flash, rect)
        if fighter is self.selected_fighter:
            pygame.draw.rect(screen, YELLOW, rect.inflate(12, 12), width=3, border_radius=8)
        self._draw_plan_tag(screen, fighter, rect)
        self._draw_info(screen, fighter, hx, hy)

    def _flashing(self, fighter):
        hit_t = self.anim.get("hit_t") if self.anim else None
        return (hit_t is not None and self.anim["t"] - hit_t < 110
                and any(h.target is fighter and h.kind in ("hit", "crit") for h in self.anim["action"].hits))

    def _draw_plan_tag(self, screen, fighter, rect):
        move = self.plans.get(id(fighter)) if self.phase == "plan" else None
        if move is None or not fighter.is_player:
            return
        label = self.move_label(fighter, move)
        self.pill(screen, label, self.tiny_font, MANA_READY if fighter.skill_ready and move == "attack" else TEXT_COLOR,
                  (rect.right + 50, rect.centery))

    def pill(self, screen, text, font, color, center, max_width=None, bg=(20, 24, 35)):
        if max_width is not None:
            text = fit_text(text, font, max_width)
        rendered = font.render(text, True, color)
        r = rendered.get_rect(center=(int(center[0]), int(center[1])))
        pygame.draw.rect(screen, bg, r.inflate(14, 6), border_radius=7)
        screen.blit(rendered, r)

    def info_x(self, fighter, hx):
        """Left edge of the name / bars block (on the outer side of the icon)."""
        half = self.icon_half(fighter)
        return hx - half - 14 - INFO_W if self.is_ally(fighter) else hx + half + 14

    def _draw_info(self, screen, fighter, hx, hy):
        x = self.info_x(fighter, hx)
        cx = x + INFO_W // 2
        boss = fighter.is_boss
        self.draw_text(screen, fighter.name, self.small_font, TEXT_COLOR, (cx, hy - 34), max_width=INFO_W + 20)
        self.draw_text(screen, self.fighter_label(fighter), self.tiny_font, RED if boss else SECONDARY_TEXT,
                       (cx, hy - 17), max_width=INFO_W + 20)
        self.draw_hp_bar(screen, x, hy - 7, self.shown_hp.get(id(fighter), fighter.hp), fighter.max_hp)
        mana = self.shown_mana.get(id(fighter), 0) / MANA_MAX
        self.draw_bar(screen, x, hy + 15, INFO_W, 7, mana, MANA_READY if fighter.skill_ready else MANA_COLOR)
        self.draw_text(screen, fit_text(self.stats_line(fighter), self.tiny_font, INFO_W + 30), self.tiny_font,
                       MANA_READY if fighter.skill_ready else SECONDARY_TEXT, (cx, hy + 33))

    def draw_action_buttons(self, screen, mouse_pos):
        """ATTACK (or the special skill's name) / RECRUIT nn% / USE ITEM, for the fighter being planned."""
        fighter = self.selected_fighter
        planning = fighter is not None and self.prompt is None
        attack_label, attack_color = "ATTACK", None
        if planning and fighter.skill_ready:
            attack_label, attack_color = fighter.skill.name.upper(), SKILL_BUTTON
        can_recruit = planning and not self.choosing_item and self.run.can_recruit(fighter)
        recruit_label = (f"RECRUIT {self.run.recruitment_chance(fighter).compatibility_pct}%"
                         if planning and fighter.in_battle and not self.choosing_item else "RECRUIT")
        self.draw_button(screen, self.attack_button, attack_label, mouse_pos,
                         enabled=planning and not self.choosing_item, color=attack_color)
        self.draw_button(screen, self.recruit_button, recruit_label, mouse_pos, enabled=can_recruit,
                         color=RECRUIT_COLOR if can_recruit else None)
        self.draw_button(screen, self.item_button, "CANCEL" if self.choosing_item else "USE ITEM", mouse_pos,
                         enabled=(planning and bool(self.plannable_items())) or self.choosing_item)
        self.hover_button = None
        if planning:
            for name, rect in (("attack", self.attack_button), ("recruit", self.recruit_button)):
                if rect.collidepoint(mouse_pos):
                    self.hover_button = name

    def _status(self):
        fighter = self.selected_fighter
        if self.prompt is not None:
            return "", TEXT_COLOR
        if self.choosing_item:
            return f"Pick an item for {fighter.name} (ESC to cancel)", YELLOW
        if fighter is not None:
            target = self.battle.target_of(fighter)
            if self.hover_button == "recruit" and self.run.can_recruit(fighter):
                check = self.run.recruitment_chance(fighter)
                return f"Recruit {check.compatibility_pct}% = {self.recruit_formula(check)}", (200, 170, 240)
            if self.hover_button == "attack" and fighter.skill_ready:
                return f"{fighter.skill.name}: {fighter.skill.description}", MANA_READY
            n = len(self.planners())
            return (f"PLAN {self.selected + 1}/{n}: {fighter.name} vs {target.name if target else '-'}"
                    f"{' - SKILL READY!' if fighter.skill_ready else ''}"), YELLOW
        if self.anim and self.anim["action"].kind in ("recruit", "refused"):
            return f"Asking {self.anim['action'].target.name} to join...", (200, 170, 240)
        if self.auto:
            return "AUTO - watching the fight. Press A (or AUTO) to take over.", GREEN
        if self.phase == "intro":
            return "Get ready...", SECONDARY_TEXT
        if self.anim:
            actor = self.anim["action"].actor
            return f"{actor.name} is moving...", (GREEN if self.is_ally(actor) else RED)
        return "", TEXT_COLOR

    def draw_roll(self, screen):
        """The recruit dice: numbers spin, then land on the roll with the verdict."""
        if not (self.anim and self.anim["action"].kind in ("recruit", "refused")):
            return
        action = self.anim["action"]
        check = action.check
        t = self.anim["t"]
        (x0, y0), (x1, y1) = self.home(action.actor), self.home(action.target)
        center = ((x0 + x1) / 2, (y0 + y1) / 2 - 50)
        landed = t >= RECRUIT_RESULT_AT
        shown = check.roll_value if landed else (int(t // 55) * 37 + 11) % 100 + 1
        color = (GREEN if check.success else RED) if landed else TEXT_COLOR
        box = pygame.Rect(0, 0, 170, 74)
        box.center = (int(center[0]), int(center[1]))
        pygame.draw.rect(screen, LOG_BG, box, border_radius=12)
        pygame.draw.rect(screen, color, box, width=3, border_radius=12)
        self.draw_text(screen, f"ROLL  {shown}", self.number_font, color, (box.centerx, box.y + 25))
        if landed:
            self.draw_text(screen, "JOINS YOUR TEAM!" if check.success else "REFUSED!", self.small_font, color,
                           (box.centerx, box.y + 55))
        else:
            self.draw_text(screen, f"needs {check.compatibility_pct} or less", self.tiny_font, SECONDARY_TEXT,
                           (box.centerx, box.y + 55))

    def banner_center(self):
        return SCREEN_W // 2, 84

    def _draw_banner(self, screen):
        """SPECIAL SKILL banner with the file's own line, across the top of the arena."""
        if not self.banner:
            return
        b = self.banner
        p = min(1.0, b["t"] / 180)
        fade = 1.0 if b["t"] < BANNER_MS - 300 else max(0.0, (BANNER_MS - b["t"]) / 300)
        cx, cy = self.banner_center()
        w = int(520 * _ease_out(p))
        if w < 20:
            return
        surf = pygame.Surface((w, 62), pygame.SRCALPHA)
        color = (90, 60, 150) if b["ally"] else (150, 50, 50)
        surf.fill((*color, int(230 * fade)))
        screen.blit(surf, (cx - w // 2, cy - 31))
        pygame.draw.rect(screen, MANA_READY, (cx - w // 2, cy - 31, w, 62), width=2)
        if p >= 1:
            self.draw_text(screen, b["title"], self.number_font, MANA_READY, (cx, cy - 12))
            self.draw_text(screen, b["sub"], self.tiny_font, TEXT_COLOR, (cx, cy + 16), max_width=w - 20)

    def _draw_bubble(self, screen, bubble):
        fighter = bubble["fighter"]
        x, y = self.position(fighter)
        lines = wrap_text(bubble["text"], self.bubble_font, 190)[:2]
        line_h = 17
        width = max(self.bubble_font.size(line)[0] for line in lines) + 18
        height = len(lines) * line_h + 10
        bottom = y - self.icon_half(fighter) - 10
        sw = screen.get_width()
        cx = max(width // 2 + 6, min(sw - width // 2 - 6, int(x)))
        rect = pygame.Rect(cx - width // 2, int(bottom - height), width, height)
        pygame.draw.rect(screen, BUBBLE_COLOR, rect, border_radius=9)
        pygame.draw.polygon(screen, BUBBLE_COLOR, [(x - 7, bottom - 1), (x + 7, bottom - 1), (x, bottom + 8)])
        for i, line in enumerate(lines):
            self.draw_text(screen, line, self.bubble_font, BUBBLE_TEXT, (cx, rect.y + 5 + line_h // 2 + i * line_h))

    def _draw_effect(self, screen, effect):
        if effect["t"] < 0:
            return
        p = effect["t"] / effect["dur"]
        if effect["kind"] == "text":
            font = self.number_font if effect["big"] else self.text_font
            self.pill(screen, effect["text"], font, effect["color"], (effect["x"], effect["y"] - 40 * _ease_out(p)))
        elif effect["kind"] == "blast":
            for i, color in enumerate((YELLOW, RED)):
                radius = int(16 + 50 * p) - i * 14
                if radius > 2:
                    pygame.draw.circle(screen, color, (int(effect["x"]), int(effect["y"])), radius, width=4)
        elif effect["kind"] == "glow":
            for i in range(6):
                angle = i * math.pi / 3 + p * 2
                r = 34 + 16 * p
                px = effect["x"] + math.cos(angle) * r
                py = effect["y"] + math.sin(angle) * r - 24 * p
                self.draw_text(screen, "+", self.number_font, effect.get("color", GREEN), (px, py))
        elif effect["kind"] == "spark":
            pygame.draw.circle(screen, MANA_READY, (int(effect["x"]), int(effect["y"] - 20 * p)), max(1, int(5 * (1 - p))))

    def _draw_log(self, screen, rect, lines_shown):
        pygame.draw.rect(screen, LOG_BG, rect, border_radius=8)
        lines = self.log[-lines_shown:]
        for i, line in enumerate(lines):
            color = TEXT_COLOR if i == len(lines) - 1 else SECONDARY_TEXT
            rendered = self.tiny_font.render(fit_text(line, self.tiny_font, rect.width - 24), True, color)
            screen.blit(rendered, (rect.x + 12, rect.y + 6 + i * 19))

    def _draw_inventory(self, screen, mouse_pos):
        usable = self.plannable_items()
        for i, rect in enumerate(self.slot_rects):
            item = self.run.inventory[i] if i < len(self.run.inventory) else None
            selectable = self.choosing_item and any(item is u for u in usable)
            color = HOVER_COLOR if selectable and rect.collidepoint(mouse_pos) else \
                (60, 80, 110) if selectable else DISABLED_COLOR
            pygame.draw.rect(screen, color, rect, border_radius=8)
            if selectable:
                pygame.draw.rect(screen, YELLOW, rect, width=2, border_radius=8)
            if item is None:
                self.draw_text(screen, "empty slot", self.tiny_font, DISABLED_TEXT, rect.center)
                continue
            reserved = any(item is r for r in self.reserved_items())
            self.draw_text(screen, item["name"], self.tiny_font, DISABLED_TEXT if reserved else TEXT_COLOR,
                           (rect.centerx, rect.y + rect.height * 0.32), max_width=rect.width - 14)
            self.draw_text(screen, item.get("role", "") + (" (planned)" if reserved else ""), self.tiny_font,
                           ITEM_COLORS.get(item.get("role"), SECONDARY_TEXT), (rect.centerx, rect.y + rect.height * 0.74))

    def _draw_prompt(self, screen, mouse_pos):
        if self.prompt_dims_screen:
            shade = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
            shade.fill(DIM)
            screen.blit(shade, (0, 0))
        prompt = self.prompt
        panel = prompt["panel"]
        pygame.draw.rect(screen, BG_COLOR if not self.prompt_dims_screen else PANEL_COLOR, panel, border_radius=14)
        pygame.draw.rect(screen, PANEL_COLOR if not self.prompt_dims_screen else HOVER_COLOR, panel, width=3,
                         border_radius=14)
        color = PROMPT_TITLE_COLORS.get(prompt["kind"], TEXT_COLOR)
        self.draw_text(screen, prompt["title"], self.big_font, color, (panel.centerx, panel.y + 38),
                       max_width=panel.width - 30)
        y = panel.y + 84
        for line in prompt["lines"]:
            for part in wrap_text(line, self.small_font, panel.width - 50):
                self.draw_text(screen, part, self.small_font, TEXT_COLOR, (panel.centerx, y))
                y += 24
        for data, name, subtitle, label, action, rect in prompt["rows"]:
            row = pygame.Rect(panel.x + 16, rect.y - 4, panel.width - 32, 44)
            pygame.draw.rect(screen, LOG_BG, row, border_radius=8)
            screen.blit(self.icon_for(data, 32), (row.x + 8, row.y + 6))
            name_s = self.small_font.render(fit_text(name, self.small_font, row.width - 230), True, TEXT_COLOR)
            screen.blit(name_s, (row.x + 50, row.y + 3))
            sub_s = self.tiny_font.render(fit_text(subtitle, self.tiny_font, row.width - 230), True, SECONDARY_TEXT)
            screen.blit(sub_s, (row.x + 50, row.y + 23))
        for label, action, rect in prompt["buttons"]:
            base = PROMPT_BUTTON_HOVER if rect.collidepoint(mouse_pos) else PROMPT_BUTTON
            self.draw_button(screen, rect, label, mouse_pos, enabled=action is not None, color=base,
                             font=self.small_font if rect.height < 45 else None)
        if prompt["auto_ms"] and self.auto:
            left = max(0, (prompt["auto_ms"] - prompt["t"]) / 1000)
            self.draw_text(screen, f"AUTO continues in {left:.1f}s", self.tiny_font, SECONDARY_TEXT,
                           (panel.centerx, panel.bottom - 12))
