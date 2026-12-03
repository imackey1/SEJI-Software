"""
engine.py
---------
The combat rules. Pure Python on purpose (no pygame, scanner or
classifier) so the rules can be unit-tested and tuned without a window.
The UI asks this module what happened and only animates the answer.

How a battle works
------------------
- Your whole team (up to 3 files) fights a GROUP of enemy files at once,
  usually as many enemies as you have fighters standing.
- Every fighter is LINKED to one opponent at the start (your 1st fighter vs
  their 1st enemy, and so on). Attacks always go to the linked opponent; if
  it falls, the fighter moves on to the next one still standing.
- The battle runs in ROUNDS. You pick a move for each of your fighters
  (attack, recruit, or use an item), then everyone - both sides - acts in
  Speed order.
- MANA: every basic attack fills the attacker's mana meter. When it's full,
  that fighter's next attack is its special skill (combat/skills.py) and the
  meter empties. Enemies do the same.
- Win the battle: earn GOLD (more for harder battles). Spend it in folders.
- A run is 9 battles. Every 3rd is a BOSS battle; the 9th boss is the
  Recycle Bin. There is NO healing between battles - only Heal items and
  healing skills - except that beating a boss fully heals your team and
  gets knocked-out fighters back up.

Every tunable number is at the top of this file or in skills.py.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Optional

from .skills import SKILLS, Skill, native_skill_key, skill_for

# ---------------------------------------------------------------------------
# Tunables
# ---------------------------------------------------------------------------

# Each hit rolls between (1 - DAMAGE_SPREAD) and (1 + DAMAGE_SPREAD) of ATK.
DAMAGE_SPREAD = 0.15

CRIT_MULTIPLIER = 1.6
CRIT_CHANCE = {"Barbarian": 0.08, "Mage": 0.12, "Rogue": 0.20}
DEFAULT_CRIT_CHANCE = 0.08

# Dodge chance = base + (defender speed - attacker speed) * DODGE_PER_SPEED,
# clamped to [DODGE_MIN, DODGE_MAX]. Rogues get a bonus. Skills can't be dodged.
DODGE_BASE = 0.06
DODGE_PER_SPEED = 0.003
DODGE_MIN = 0.03
DODGE_MAX = 0.30
ROGUE_DODGE_BONUS = 0.05

# Mana: how much one basic attack adds. The skill fires when it reaches MANA_MAX.
MANA_MAX = 100
MANA_GAIN = {"Barbarian": 34, "Mage": 50, "Rogue": 34}   # 3 attacks, 2 for Mages
DEFAULT_MANA_GAIN = 34

# Status effects from skills
BURN_PER_ROUND = 0.35          # x the burner's ATK, each round
EXECUTE_THRESHOLD = 0.35       # Execute does double damage below this share of HP
DRAIN_FRACTION = 0.60          # Corrupt Data heals this share of its damage
WALL_WORDS_FOR_MAX = 2500      # Wall of Text: +0.8 ATK multiplier at this many words
WALL_MAX_BONUS = 0.8

# Items
HEAL_FRACTION = 0.40           # Heal restores this share of max HP (to your most hurt fighter)
GRENADE_DAMAGE = 22            # Grenade damage to the user's linked enemy; can't miss
EQUIPMENT_ATK_BONUS = 3        # Equipment: +ATK for the whole team for the rest of the run
INVENTORY_SIZE = 4

# No healing between battles. Beating a BOSS heals your team to this share
# of max HP and gets knocked-out fighters back up (with the same share).
BOSS_CLEAR_HEAL = 1.0

# Enemy groups: the lead enemy of each battle + extras: one fewer than you
# have fighters standing (GROUP_SIZE_OFFSET), never fewer than 1. Bosses
# bring the full count. Extras are weaker than the lead.
#
# Balance (simulated, 300 runs each, 9 battles, at most 4 Heals to buy):
# no healing items ~5% of runs won; Heals but no recruiting ~29%;
# recruiting only at 70%+ odds ~72%; gambling at 45% odds ~41%.
EXTRA_ENEMY_FACTOR = 0.72
GROUP_SIZE_OFFSET = -1

# Gold for winning: per enemy beaten or recruited = GOLD_PER_ENEMY x the
# battle's difficulty (0.41 at the start -> 0.82 at the Recycle Bin), plus a
# bonus for each boss.
GOLD_PER_ENEMY = 35
BOSS_GOLD_BONUS = 40

# Folder prices
ITEM_PRICES = {"Heal": 20, "Grenade": 25, "Equipment": 45, "Junk": 5}
SKILL_PRICE = 30
HIRE_BASE_PRICE = 10            # + (HP + 3 x ATK + Speed) / 4

# AUTO hands control back when one of your fighters falls below this share
# of HP and you're carrying something that could help.
LOW_HP_FRACTION = 0.35

# Recruitment: RECRUIT is a move. Each of your fighters can try to recruit
# the enemy it's linked to.
#
#     recruit chance % = damage dealt % x compatibility        (capped at RECRUIT_MAX_CHANCE)
#
#     damage dealt %  = how much of the enemy's HP is gone. 0% at full HP.
#     compatibility   = RECRUIT_BASE_COMPAT
#                       + RECRUIT_SAME_CLASS_BONUS if the two are the same class
#                       + RECRUIT_TRAIT_BONUS per personality trait they share
#                         (the NLG's traits: size, kind of file, age, edit habits...),
#                         up to RECRUIT_MAX_TRAIT_BONUS
#                       - RECRUIT_REFUSAL_PENALTY for each time it already said no this battle
#                       x RECRUIT_BOSS_FACTOR if it's the boss
#
# A "yes" takes the enemy out of the fight; it joins your team afterwards.
# A "no" uses the move, and the insulted enemy immediately hits back with a
# guaranteed critical hit.
TEAM_SIZE = 3
RECRUIT_BASE_COMPAT = 0.70
RECRUIT_SAME_CLASS_BONUS = 0.30
RECRUIT_TRAIT_BONUS = 0.10
RECRUIT_MAX_TRAIT_BONUS = 0.40
RECRUIT_BOSS_FACTOR = 0.50
RECRUIT_REFUSAL_PENALTY = 0.15
RECRUIT_MAX_CHANCE = 95
RECRUIT_JOIN_MIN_HP = 0.50          # a recruit joins with at least this share of its HP

# AUTO never gambles on its own. It pauses (once per battle) when a
# fighter's recruit chance first reaches this, so you can decide.
AUTO_RECRUIT_PAUSE_PCT = 50

# Team full? Recruiting or hiring someone new means letting a teammate go.
# Most of the time they leave something behind: an item, or they teach one
# of your fighters their special skill.
FAREWELL_GIFT_CHANCE = 0.75
FAREWELL_SKILL_SHARE = 0.50
FAREWELL_ITEMS = {"Barbarian": "Grenade", "Mage": "Heal", "Rogue": "Grenade"}

ITEM_DESCRIPTIONS = {
    "Heal": f"Restores {int(HEAL_FRACTION * 100)}% of max HP to your most hurt fighter",
    "Grenade": f"Deals {GRENADE_DAMAGE} damage to the user's target - can't miss",
    "Equipment": f"+{EQUIPMENT_ATK_BONUS} ATK for your whole team, for the rest of the run",
    "Junk": "No combat use",
}
USABLE_IN_BATTLE = {"Heal", "Grenade"}


# ---------------------------------------------------------------------------
# Fighters
# ---------------------------------------------------------------------------

@dataclass(eq=False)  # compared by identity: two copies of a file are different fighters
class Combatant:
    name: str
    fighter_class: str
    max_hp: int
    hp: int
    atk: int
    speed: int
    is_player: bool = False
    data: dict = field(default_factory=dict, repr=False)  # the original fighter dict
    # Battle state (reset at the start of each battle)
    mana: int = 0
    shield: int = 0
    stunned: bool = False
    blinded: bool = False
    burn_damage: int = 0
    burn_rounds: int = 0
    bonus_atk: int = 0
    recruited: bool = False   # an enemy that agreed to join you: out of the fight
    refusals: int = 0         # times this enemy has said no this battle
    enraged: bool = False     # just said no: its next attack is a sure crit

    @classmethod
    def from_dict(cls, data: dict, is_player: bool = False) -> "Combatant":
        max_hp = max(1, int(data.get("hp", 1)))
        return cls(
            name=data.get("name", "???"),
            fighter_class=str(data.get("class", "")),
            max_hp=max_hp,
            hp=max_hp,
            atk=max(1, int(data.get("atk", 10))),
            speed=max(1, int(data.get("speed", 30))),
            is_player=is_player,
            data=data,
        )

    @property
    def alive(self) -> bool:
        return self.hp > 0

    @property
    def in_battle(self) -> bool:
        return self.alive and not self.recruited

    @property
    def hp_fraction(self) -> float:
        return self.hp / self.max_hp

    @property
    def power(self) -> int:
        return self.atk + self.bonus_atk

    @property
    def skill(self) -> Skill:
        return skill_for(self.data)

    @property
    def mana_gain(self) -> int:
        return MANA_GAIN.get(self.fighter_class, DEFAULT_MANA_GAIN)

    @property
    def skill_ready(self) -> bool:
        return self.mana >= MANA_MAX

    @property
    def is_boss(self) -> bool:
        return bool(self.data.get("boss"))

    def reset_for_battle(self):
        self.mana = 0
        self.shield = 0
        self.stunned = self.blinded = self.enraged = False
        self.burn_damage = self.burn_rounds = 0
        self.bonus_atk = 0
        self.refusals = 0


@dataclass
class Hit:
    """What happened to one fighter during an action."""
    target: Combatant
    kind: str                 # "hit", "crit", "dodge", "miss", "heal", "shield", "status"
    amount: int = 0           # HP lost (or healed / shield gained)
    absorbed: int = 0         # damage the shield soaked up
    knocked_out: bool = False
    note: str = ""            # "STUNNED", "BURNING", "BLINDED", "+6 ATK", ...


@dataclass
class Action:
    """One fighter's move, and everything it caused."""
    actor: Combatant
    kind: str                 # "attack", "skill", "item", "recruit", "refused", "stunned", "burn"
    target: Optional[Combatant] = None
    hits: list = field(default_factory=list)
    skill: Optional[Skill] = None
    item: Optional[dict] = None
    check: Optional["RecruitmentCheck"] = None
    callout: str = ""         # what the actor shouts (special skills)
    message: str = ""         # one line for the combat log


def crit_chance(attacker: Combatant) -> float:
    return CRIT_CHANCE.get(attacker.fighter_class, DEFAULT_CRIT_CHANCE)


def dodge_chance(attacker: Combatant, defender: Combatant) -> float:
    chance = DODGE_BASE + (defender.speed - attacker.speed) * DODGE_PER_SPEED
    if defender.fighter_class == "Rogue":
        chance += ROGUE_DODGE_BONUS
    return max(DODGE_MIN, min(DODGE_MAX, chance))


# ---------------------------------------------------------------------------
# One battle: your team vs a group of enemies
# ---------------------------------------------------------------------------

class Battle:
    def __init__(self, team: list, enemies: list, rng: Optional[random.Random] = None):
        self.team = team              # the run's team list (shared)
        self.enemies = list(enemies)
        self.rng = rng or random.Random()
        self.round = 1
        for fighter in self.team + self.enemies:
            fighter.reset_for_battle()
        # Predetermined pairings: your i-th fighter standing vs the i-th enemy.
        standing = [m for m in self.team if m.alive]
        self.links = {}
        for i, member in enumerate(standing):
            self.links[id(member)] = self.enemies[i % len(self.enemies)]
        for j, enemy in enumerate(self.enemies):
            self.links[id(enemy)] = standing[j % len(standing)] if standing else None

    # --- who's who
    def side_of(self, fighter: Combatant) -> list:
        return self.team if any(fighter is m for m in self.team) else self.enemies

    def opponents_of(self, fighter: Combatant) -> list:
        return self.enemies if self.side_of(fighter) is self.team else self.team

    def standing(self, side: list) -> list:
        return [f for f in side if f.in_battle]

    def target_of(self, fighter: Combatant) -> Optional[Combatant]:
        """Its linked opponent, or the next one standing if that one is out."""
        linked = self.links.get(id(fighter))
        if linked is not None and linked.in_battle:
            return linked
        opponents = self.opponents_of(fighter)
        if not opponents:
            return None
        start = next((i for i, o in enumerate(opponents) if o is linked), 0)
        for k in range(len(opponents)):
            candidate = opponents[(start + k) % len(opponents)]
            if candidate.in_battle:
                self.links[id(fighter)] = candidate  # re-link for the rest of the fight
                return candidate
        return None

    @property
    def won(self) -> bool:
        return not self.standing(self.enemies) and bool(self.standing(self.team))

    @property
    def lost(self) -> bool:
        return not self.standing(self.team)

    @property
    def over(self) -> bool:
        return self.won or self.lost

    def turn_order(self) -> list:
        """Everyone still fighting, fastest first (ties broken at random)."""
        fighters = self.standing(self.team) + self.standing(self.enemies)
        keyed = [(-f.speed, self.rng.random(), i, f) for i, f in enumerate(fighters)]
        return [f for *_, f in sorted(keyed, key=lambda k: k[:3])]

    # --- actions
    def attack(self, actor: Combatant) -> Optional[Action]:
        """A basic attack on the linked opponent, or the special skill if mana is full."""
        if not actor.in_battle:
            return None
        if actor.stunned:
            actor.stunned = False
            return Action(actor, "stunned", message=f"{actor.name} is stuck in a loop and loses its turn!")
        target = self.target_of(actor)
        if target is None:
            return None
        if actor.skill_ready:
            return self._use_skill(actor, target)

        actor.mana = min(MANA_MAX, actor.mana + actor.mana_gain)
        if actor.blinded:
            actor.blinded = False
            return Action(actor, "attack", target, [Hit(target, "miss")],
                          message=f"{actor.name} is still seeing spots and misses {target.name}!")
        if self.rng.random() < dodge_chance(actor, target):
            if actor.enraged:
                actor.enraged = False
            return Action(actor, "attack", target, [Hit(target, "dodge")],
                          message=f"{target.name} dodged {actor.name}'s attack!")
        force_crit = actor.enraged
        actor.enraged = False
        hit = self._damage(actor, target, 1.0, force_crit=force_crit)
        verb = "CRITICAL HIT! " if hit.kind == "crit" else ""
        return Action(actor, "attack", target, [hit], message=f"{verb}{actor.name} hits {target.name} for {hit.amount}")

    def _damage(self, attacker: Combatant, target: Combatant, multiplier: float,
                force_crit: bool = False, can_crit: bool = True) -> Hit:
        amount = attacker.power * multiplier * self.rng.uniform(1 - DAMAGE_SPREAD, 1 + DAMAGE_SPREAD)
        kind = "hit"
        if force_crit or (can_crit and self.rng.random() < crit_chance(attacker)):
            amount *= CRIT_MULTIPLIER
            kind = "crit"
        amount = max(1, round(amount))
        return self._apply_damage(target, amount, kind)

    def _apply_damage(self, target: Combatant, amount: int, kind: str = "hit") -> Hit:
        absorbed = min(target.shield, amount)
        target.shield -= absorbed
        lost = amount - absorbed
        target.hp = max(0, target.hp - lost)
        return Hit(target, kind, lost, absorbed, knocked_out=not target.alive)

    def _use_skill(self, actor: Combatant, target: Combatant) -> Action:
        skill = actor.skill
        actor.mana = 0
        allies = self.standing(self.side_of(actor))
        foes = self.standing(self.opponents_of(actor))
        hits = []
        effect = skill.effect

        if effect == "multi":
            for _ in range(skill.hits):
                if target.in_battle:
                    hits.append(self._damage(actor, target, skill.power))
        elif effect == "aoe":
            hits = [self._damage(actor, foe, skill.power) for foe in foes]
        elif effect == "execute":
            multiplier = skill.power * (2 if target.hp_fraction < EXECUTE_THRESHOLD else 1)
            hits.append(self._damage(actor, target, multiplier))
        elif effect == "crit":
            hits.append(self._damage(actor, target, skill.power, force_crit=True))
        elif effect == "wall":
            words = int(getattr(actor.data.get("metadata"), "word_count", 0) or 0)
            bonus = WALL_MAX_BONUS * min(1.0, words / WALL_WORDS_FOR_MAX)
            hits.append(self._damage(actor, target, skill.power + bonus))
        elif effect == "drain":
            hit = self._damage(actor, target, skill.power)
            healed = min(actor.max_hp - actor.hp, round((hit.amount + hit.absorbed) * DRAIN_FRACTION))
            actor.hp += healed
            hits += [hit, Hit(actor, "heal", healed)]
        elif effect in ("stun", "blind", "burn"):
            hit = self._damage(actor, target, skill.power)
            hits.append(hit)
            if target.alive:
                if effect == "stun":
                    target.stunned = True
                    hit.note = "STUNNED"
                elif effect == "blind":
                    target.blinded = True
                    hit.note = "BLINDED"
                else:
                    target.burn_damage = max(1, round(actor.power * BURN_PER_ROUND))
                    target.burn_rounds = skill.burn_rounds
                    hit.note = "BURNING"
        elif effect == "heal_team":
            for ally in allies:
                healed = min(ally.max_hp - ally.hp, round(ally.max_hp * skill.power))
                ally.hp += healed
                hits.append(Hit(ally, "heal", healed))
        elif effect == "shield":
            amount = round(actor.max_hp * skill.power)
            for ally in allies:
                ally.shield += amount
                hits.append(Hit(ally, "shield", amount, note="SHIELD"))
        elif effect == "rally":
            for ally in allies:
                ally.bonus_atk += skill.bonus
                hits.append(Hit(ally, "status", note=f"+{skill.bonus} ATK"))
        else:  # "strike" and anything unknown: one big hit
            hits.append(self._damage(actor, target, skill.power))

        damage = sum(h.amount for h in hits if h.kind in ("hit", "crit"))
        summary = {
            "heal_team": "heals the team", "shield": "shields the team",
            "rally": f"rallies the team (+{skill.bonus} ATK)",
        }.get(effect, f"{damage} damage" + (f" to {target.name}" if effect not in ("aoe",) else " to every enemy"))
        return Action(actor, "skill", target, hits, skill=skill,
                      callout=skill.callout(self.rng, actor.name, target.name),
                      message=f"{actor.name} uses {skill.name.upper()}! {summary}")

    def counterattack(self, enemy: Combatant, victim: Combatant) -> Optional[Action]:
        """An enemy you just insulted with a recruit offer swings at you right away (sure crit)."""
        if not (enemy.in_battle and victim.in_battle):
            return None
        if self.rng.random() < dodge_chance(enemy, victim):
            enemy.enraged = False
            return Action(enemy, "attack", victim, [Hit(victim, "dodge")],
                          message=f"{victim.name} dodged {enemy.name}'s angry swing!")
        enemy.enraged = False
        hit = self._damage(enemy, victim, 1.0, force_crit=True)
        return Action(enemy, "attack", victim, [hit],
                      message=f"Insulted, {enemy.name} lashes out at {victim.name} for {hit.amount}!")

    def use_item(self, user: Combatant, item: dict) -> Action:
        role = item.get("role")
        if role == "Heal":
            patient = min(self.standing(self.side_of(user)), key=lambda f: f.hp_fraction)
            healed = min(patient.max_hp - patient.hp, round(patient.max_hp * HEAL_FRACTION))
            patient.hp += healed
            return Action(user, "item", patient, [Hit(patient, "heal", healed)], item=item,
                          message=f"{user.name} used {item['name']} (Heal) on {patient.name}: +{healed} HP")
        if role == "Grenade":
            target = self.target_of(user)
            hit = self._apply_damage(target, GRENADE_DAMAGE, "hit")
            return Action(user, "item", target, [hit], item=item,
                          message=f"{user.name} threw {item['name']} (Grenade) at {target.name}: {GRENADE_DAMAGE} damage")
        raise ValueError(f"{role} items can't be used in battle")

    def end_round(self) -> list:
        """Burns tick at the end of every round. Returns one Action per burn."""
        ticks = []
        for fighter in self.standing(self.team) + self.standing(self.enemies):
            if fighter.burn_rounds > 0:
                fighter.burn_rounds -= 1
                hit = self._apply_damage(fighter, fighter.burn_damage, "hit")
                hit.note = "BURN"
                ticks.append(Action(fighter, "burn", fighter, [hit],
                                    message=f"{fighter.name} burns for {hit.amount}"))
        self.round += 1
        return ticks


# ---------------------------------------------------------------------------
# Recruiting
# ---------------------------------------------------------------------------

@dataclass
class RecruitmentCheck:
    """One recruitment attempt (the RECRUITMENT_CHECK table in our data model)."""
    battle_number: int
    enemy: str
    compatibility_pct: int          # the final chance, in percent
    reasons: list                   # why the compatibility is what it is
    roll_value: int = 0             # 1-100; at or under compatibility_pct = joins
    success: bool = False
    enemy_hp_pct: int = 100         # enemy HP left when you asked
    compatibility: float = 1.0      # the multiplier from class + shared traits
    recruiter: str = ""

    @property
    def damage_pct(self) -> int:
        return 100 - self.enemy_hp_pct


def _traits(fighter: Combatant) -> set:
    return set(fighter.data.get("traits") or [])


def compatibility(you: Combatant, them: Combatant) -> tuple:
    """How well two files get along: a multiplier, and the reasons for it."""
    value = RECRUIT_BASE_COMPAT
    reasons = [f"base x{RECRUIT_BASE_COMPAT:.2f}"]
    if you.fighter_class and you.fighter_class == them.fighter_class:
        value += RECRUIT_SAME_CLASS_BONUS
        reasons.append(f"both {them.fighter_class}s +{RECRUIT_SAME_CLASS_BONUS:.2f}")
    shared = sorted(_traits(you) & _traits(them))
    if shared:
        bonus = min(RECRUIT_MAX_TRAIT_BONUS, RECRUIT_TRAIT_BONUS * len(shared))
        value += bonus
        reasons.append(f"both {', '.join(t.replace('_', ' ') for t in shared)} +{bonus:.2f}")
    if them.refusals:
        penalty = RECRUIT_REFUSAL_PENALTY * them.refusals
        value = max(0.0, value - penalty)
        reasons.append(f"refused {them.refusals}x -{penalty:.2f}")
    if them.data.get("final"):
        value = 0.0
        reasons.append("the Recycle Bin never joins anyone")
    elif them.is_boss:
        value *= RECRUIT_BOSS_FACTOR
        reasons.append(f"boss x{RECRUIT_BOSS_FACTOR:.2f}")
    return round(value, 2), reasons


def recruit_chance_pct(damage_fraction: float, compat: float) -> int:
    """recruit chance % = damage dealt % x compatibility, capped. 0 until you've landed a hit."""
    if damage_fraction <= 0 or compat <= 0:
        return 0
    return max(1, min(RECRUIT_MAX_CHANCE, round(100 * damage_fraction * compat)))


# ---------------------------------------------------------------------------
# Folders: files that don't fight. They teach, sell and can be hired.
# ---------------------------------------------------------------------------

@dataclass(eq=False)
class Resident:
    kind: str          # "teacher", "shop", "hire"
    data: dict         # a fighter dict (teacher / hire) or an item dict (shop)
    price: int
    sold: bool = False

    @property
    def name(self) -> str:
        return self.data.get("name", "???")

    @property
    def skill(self) -> Skill:
        return skill_for(self.data)


@dataclass(eq=False)
class Folder:
    name: str
    residents: list
    data: dict = field(default_factory=dict)   # for the folder's own icon

    @property
    def open_residents(self) -> list:
        return [r for r in self.residents if not r.sold]


def hire_price(fighter: dict) -> int:
    return HIRE_BASE_PRICE + round((int(fighter.get("hp", 0)) + 3 * int(fighter.get("atk", 0))
                                    + int(fighter.get("speed", 0))) / 4)


def price_for(kind: str, data: dict) -> int:
    if kind == "shop":
        return ITEM_PRICES.get(data.get("role"), 10)
    if kind == "teacher":
        return SKILL_PRICE
    return hire_price(data)


def _apply_stat(member: Combatant, stat: str, amount: int):
    if stat == "max_hp":
        member.max_hp += amount
        if member.alive:
            member.hp += amount
    else:
        setattr(member, stat, getattr(member, stat) + amount)


# ---------------------------------------------------------------------------
# A run: several battles in a row. HP, team, gold and items carry over.
# ---------------------------------------------------------------------------

class Run:
    def __init__(self, player: dict, enemies: list, loot: Optional[list] = None,
                 rng: Optional[random.Random] = None, reserve: Optional[list] = None,
                 folders: Optional[list] = None):
        """
        player:  your fighter dict
        enemies: the LEAD enemy of each battle, in order; bosses have "boss": True
        loot:    item dicts that beaten enemies can drop
        reserve: other fighter dicts that can join a battle as extra enemies
        folders: [{"name", "residents": [{"kind", "data"}, ...]}, ...] from game/roster.py
        """
        self.rng = rng or random.Random()
        self.team = [Combatant.from_dict(player, is_player=True)]
        self.recruitment_checks: list = []
        self.enemies = list(enemies)
        self.reserve = list(reserve or [])
        self.loot_pool = list(loot or [])
        self.inventory: list = []
        self.equipped: list = []
        self.gold = 0
        self.last_reward = 0
        self.index = -1
        self.battle: Optional[Battle] = None
        self.joining: list = []           # agreed to join during this battle; added once it ends
        self.pending_recruit: Optional[Combatant] = None  # joining, but the team is full
        self.folders = [Folder(f["name"], [Resident(r["kind"], r["data"], r.get("price") or price_for(r["kind"], r["data"]))
                                           for r in f.get("residents", [])], f.get("data", {}))
                        for f in (folders or [])]
        self._used_extras: set = set()

    # --- progress
    @property
    def player(self) -> Combatant:
        """Your first fighter still standing (your own file, if it's up)."""
        return next((m for m in self.team if m.alive), self.team[0])

    @property
    def total_battles(self) -> int:
        return len(self.enemies)

    @property
    def battle_number(self) -> int:
        return self.index + 1

    @property
    def is_final_battle(self) -> bool:
        return self.index == len(self.enemies) - 1

    @property
    def has_next_battle(self) -> bool:
        return self.index + 1 < len(self.enemies)

    @property
    def lost(self) -> bool:
        return not any(member.alive for member in self.team)

    @property
    def won(self) -> bool:
        return self.battle is not None and self.battle.won and not self.has_next_battle

    @property
    def difficulty(self) -> float:
        return float(self.enemies[self.index].get("difficulty", 1.0)) if self.index >= 0 else 1.0

    def start_next_battle(self) -> Battle:
        # No resting: HP (and knocked-out teammates) carry straight over.
        self.index += 1
        self.battle = Battle(self.team, self._enemy_group(), self.rng)
        return self.battle

    def _enemy_group(self) -> list:
        lead = Combatant.from_dict(self.enemies[self.index])
        group = [lead]
        standing = sum(1 for m in self.team if m.alive)
        offset = 0 if self.enemies[self.index].get("boss") else GROUP_SIZE_OFFSET
        wanted = max(1, standing + offset) - 1
        on_team = {m.name for m in self.team}
        taken = {lead.name}
        future = {e.get("name") for e in self.enemies[self.index + 1:]}
        # Prefer files that haven't fought yet; reuse beaten ones only if we run out
        pool = [d for d in self.reserve if d.get("name") not in self._used_extras]
        pool += [d for d in self.reserve if d.get("name") in self._used_extras]
        pool += [e for e in self.enemies[:self.index]]
        step = self.difficulty * EXTRA_ENEMY_FACTOR
        for data in pool:
            if len(group) > wanted:
                break
            name = data.get("name")
            if name in on_team or name in taken or name in future:
                continue
            extra = dict(data)
            extra["base_hp"] = data.get("base_hp", data.get("hp"))
            extra["base_atk"] = data.get("base_atk", data.get("atk"))
            extra["hp"] = max(1, round(extra["base_hp"] * step))
            extra["atk"] = max(1, round(extra["base_atk"] * step))
            extra["boss"] = False
            group.append(Combatant.from_dict(extra))
            taken.add(name)
            self._used_extras.add(name)
        return group

    @property
    def is_boss_battle(self) -> bool:
        return 0 <= self.index < len(self.enemies) and bool(self.enemies[self.index].get("boss"))

    def finish_battle(self) -> dict:
        """
        Call once when a battle is won. Pays out the gold, and if it was a
        boss battle, heals the whole team and revives anyone knocked out.
        Returns {"gold": amount, "healed": True/False}.
        """
        gold = self.battle_reward()
        healed = self.is_boss_battle
        if healed:
            for member in self.team:
                member.hp = max(member.hp, min(member.max_hp, round(member.max_hp * BOSS_CLEAR_HEAL)))
        return {"gold": gold, "healed": healed}

    def battle_reward(self) -> int:
        """Gold for the battle just won (call once). Harder battles pay more."""
        beaten = [e for e in self.battle.enemies if not e.alive or e.recruited]
        reward = sum(round(GOLD_PER_ENEMY * self.difficulty) for _ in beaten)
        if any(e.is_boss for e in beaten):
            reward += BOSS_GOLD_BONUS
        self.gold += reward
        self.last_reward = reward
        return reward

    # --- the team
    @property
    def team_full(self) -> bool:
        return len(self.team) >= TEAM_SIZE

    def standing_team(self) -> list:
        return [m for m in self.team if m.alive]

    def recruitment_chance(self, recruiter: Optional[Combatant] = None,
                           target: Optional[Combatant] = None) -> RecruitmentCheck:
        """Work out (but don't roll) the chance `recruiter`'s linked enemy agrees to join."""
        recruiter = recruiter or self.player
        target = target or self.battle.target_of(recruiter)
        compat, reasons = compatibility(recruiter, target)
        pct = recruit_chance_pct(1 - target.hp_fraction, compat)
        return RecruitmentCheck(self.battle_number, target.name, pct, reasons,
                                enemy_hp_pct=round(target.hp_fraction * 100), compatibility=compat,
                                recruiter=recruiter.name)

    def can_recruit(self, recruiter: Optional[Combatant] = None) -> bool:
        recruiter = recruiter or self.player
        if self.battle is None or self.battle.over or not recruiter.in_battle:
            return False
        target = self.battle.target_of(recruiter)
        return target is not None and self.recruitment_chance(recruiter, target).compatibility_pct > 0

    def attempt_recruit(self, recruiter: Combatant) -> Action:
        """
        Use this fighter's move to ask its linked enemy to join. Roll 1-100:
        at or under the chance, the enemy leaves the fight and joins after
        it. Otherwise it refuses - call battle.counterattack() next.
        """
        target = self.battle.target_of(recruiter)
        check = self.recruitment_chance(recruiter, target)
        check.roll_value = self.rng.randint(1, 100)
        check.success = check.roll_value <= check.compatibility_pct
        self.recruitment_checks.append(check)
        odds = f"rolled {check.roll_value}, needed {check.compatibility_pct} or less"
        if not check.success:
            target.refusals += 1
            target.enraged = True
            return Action(recruiter, "refused", target, check=check,
                          message=f"{target.name} refused {recruiter.name}! ({odds})")
        target.recruited = True
        self.joining.append(self._make_recruit(target))
        return Action(recruiter, "recruit", target, check=check,
                      message=f"{target.name} agreed to join you! ({odds})")

    def _make_recruit(self, enemy: Combatant) -> Combatant:
        data = dict(enemy.data)
        # Its real stats, not the weakened early-run version, but it keeps the
        # share of HP it had left (it heals when the team rests).
        data["hp"] = data.get("base_hp", data.get("hp"))
        data["atk"] = data.get("base_atk", data.get("atk"))
        data["boss"] = False
        recruit = Combatant.from_dict(data, is_player=True)
        recruit.hp = max(1, round(recruit.max_hp * max(enemy.hp_fraction, RECRUIT_JOIN_MIN_HP)))
        recruit.atk += EQUIPMENT_ATK_BONUS * len(self.equipped)
        return recruit

    def next_joiner(self) -> Optional[Combatant]:
        """
        After a battle: bring in the next file that agreed to join. If the team
        has room it joins and is returned; if not, it becomes pending_recruit
        (release() or keep_team()) and is returned too. None when nobody's left.
        """
        if not self.joining:
            return None
        recruit = self.joining.pop(0)
        if self.team_full:
            self.pending_recruit = recruit
        else:
            self.team.append(recruit)
        return recruit

    def releasable(self) -> list:
        """Who you could let go to make room: any teammate except your own file."""
        return list(self.team[1:])

    def release(self, member: Combatant) -> dict:
        """
        Let a teammate go so the pending recruit can join. Returns their
        farewell gift: {"kind": "skill" | "item" | "none", "text": ...}. A
        "skill" gift has "skill" (a key in SKILLS): call teach() to give it
        to one of your fighters.
        """
        self.team.remove(member)
        self.team.append(self.pending_recruit)
        self.pending_recruit = None
        return self._farewell_gift(member)

    def keep_team(self) -> str:
        name = self.pending_recruit.name
        self.pending_recruit = None
        return name

    def _farewell_gift(self, member: Combatant) -> dict:
        if self.rng.random() >= FAREWELL_GIFT_CHANCE:
            return {"kind": "none", "text": f"{member.name} left without a word."}
        give_skill = self.rng.random() < FAREWELL_SKILL_SHARE
        role = FAREWELL_ITEMS.get(member.fighter_class, "Heal")
        if not give_skill and self.inventory_full:
            give_skill = True  # no room for an item: they teach you something instead
        if give_skill:
            skill = member.skill
            return {"kind": "skill", "skill": skill.key,
                    "text": f"{member.name} offers to teach its skill {skill.name}: {skill.description}."}
        item = {"name": f"Gift from {member.name}", "role": role, "description": ITEM_DESCRIPTIONS[role]}
        self.inventory.append(item)
        return {"kind": "item", "item": item, "text": f"{member.name} left you a {role}: {ITEM_DESCRIPTIONS[role]}."}

    def teach(self, member: Combatant, skill_key: str) -> str:
        """`member` learns a skill. It replaces the special skill it had."""
        old = member.skill.name
        member.data = dict(member.data, skill=skill_key)
        return f"{member.name} forgot {old} and learned {SKILLS[skill_key].name}!"

    # --- folders
    def can_afford(self, resident: Resident) -> bool:
        return self.gold >= resident.price

    def buy_item(self, resident: Resident) -> str:
        if resident.sold or not self.can_afford(resident):
            return "Can't buy that."
        if resident.data.get("role") != "Equipment" and self.inventory_full:
            return "Your inventory is full."
        self.gold -= resident.price
        resident.sold = True
        return f"Bought {resident.name} for {resident.price}g. " + self.take(dict(resident.data))

    def learn_from(self, resident: Resident, member: Combatant) -> str:
        if resident.sold or not self.can_afford(resident):
            return "Can't afford that."
        self.gold -= resident.price
        resident.sold = True
        return self.teach(member, resident.skill.key)

    def hire(self, resident: Resident) -> Optional[Combatant]:
        """Pay to bring a folder file onto your team (a full team means someone leaves: see next_joiner)."""
        if resident.sold or not self.can_afford(resident):
            return None
        self.gold -= resident.price
        resident.sold = True
        data = dict(resident.data, boss=False)
        recruit = Combatant.from_dict(data, is_player=True)
        recruit.atk += EQUIPMENT_ATK_BONUS * len(self.equipped)
        self.joining.append(recruit)
        return self.next_joiner()

    # --- items
    def drop_loot(self) -> Optional[dict]:
        if not self.loot_pool:
            return None
        return self.loot_pool.pop(self.rng.randrange(len(self.loot_pool)))

    @property
    def inventory_full(self) -> bool:
        return len(self.inventory) >= INVENTORY_SIZE

    def take(self, item: dict) -> str:
        """Pick up an item. Equipment is worn immediately and doesn't use a slot."""
        if item.get("role") == "Equipment":
            self.equipped.append(item)
            for member in self.team:
                member.atk += EQUIPMENT_ATK_BONUS
            return f"Equipped {item['name']}: team ATK +{EQUIPMENT_ATK_BONUS}"
        if self.inventory_full:
            return "Inventory full"
        self.inventory.append(item)
        return f"{item['name']} added to inventory"

    def usable_items(self) -> list:
        return [item for item in self.inventory if item.get("role") in USABLE_IN_BATTLE]

    def use_item(self, user: Combatant, item: dict) -> Action:
        action = self.battle.use_item(user, item)
        self.inventory.remove(item)
        return action

    # --- a fighter's move for the round
    def act(self, actor: Combatant, move=None) -> Optional[Action]:
        """
        Carry out one fighter's move. move: None/"attack", "recruit", or
        ("item", item). Enemies always attack.
        """
        if not actor.in_battle:
            return None
        if move == "recruit" and self.can_recruit(actor) and not actor.stunned:
            return self.attempt_recruit(actor)
        if isinstance(move, tuple) and move[0] == "item" and move[1] in self.inventory and not actor.stunned:
            return self.use_item(actor, move[1])
        return self.battle.attack(actor)

    def needs_decision(self) -> Optional[str]:
        """
        Why AUTO should stop and hand control back before planning a round,
        or None. AUTO only ever attacks - items and recruiting are your call.
        """
        if self.usable_items() and any(m.hp_fraction < LOW_HP_FRACTION for m in self.battle.standing(self.team)):
            return "low_hp"
        if self.best_recruit_chance() >= AUTO_RECRUIT_PAUSE_PCT:
            return "recruit"
        return None

    def best_recruit_chance(self) -> int:
        chances = [self.recruitment_chance(m).compatibility_pct
                   for m in self.battle.standing(self.team) if self.can_recruit(m)]
        return max(chances, default=0)


def item_description(item: dict) -> str:
    return ITEM_DESCRIPTIONS.get(item.get("role"), "")
