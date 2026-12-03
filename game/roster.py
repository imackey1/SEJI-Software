"""
roster.py
---------
Turns a scan into the fighter data the UI draws and battles with.

The UI only ever sees plain dicts, in the same shape it already used for
its demo characters:

    {
        "name": "quarterly_report.docx",
        "class": "Mage",                     # Barbarian / Mage / Rogue
        "hp": 61, "atk": 21, "speed": 44,
        "description": "A careful and strategic fighter.",
        "traits": ["small", "document", "old"],  # its personality (nlg.interpret_metadata);
                                                  # recruiting compares these
        "metadata": <scanner.DesktopItem>,   # what the NLG reads
    }

so the UI never has to import the scanner, the classifier, or the NLG.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional

import os

import nlg
from classes_loot_equipment import ClassificationResult, FighterClass, classify_fighters
from scanner import DesktopItem, read_item, scan_desktop, scan_folder
from scanner.recycle_bin import recycle_bin_fighter_fields

from .stats import CLASS_DESCRIPTIONS, Stats, base_stats

# The order the character-select screen tries to fill, one of each first.
LINEUP_CLASS_ORDER = (FighterClass.BARBARIAN, FighterClass.MAGE, FighterClass.ROGUE)

# A run is 9 battles in three acts of 3. The 3rd battle of each act is a
# BOSS (the strongest file of that act, made tougher still); beating one
# fully heals your team - the only healing besides items and skills. The
# 9th battle is always the Recycle Bin.
# Each number scales that battle's enemies' HP and ATK.
RUN_LENGTH = 9
BOSS_EVERY = 3
DIFFICULTY_RAMP = (0.41, 0.45, 0.57,   0.49, 0.54, 0.67,   0.59, 0.64, 0.82)
BOSS_STAT_BOOST = 1.30

# The final boss. It isn't a file, so it has its own stats and skill
# (combat/skills.py: "Empty Recycle Bin" hits your whole team).
# In desktop mode its real desktop icon comes out to fight.
RECYCLE_BIN = {
    "name": "Recycle Bin", "class": "Barbarian", "hp": 195, "atk": 16, "speed": 40,
    "skill": "empty_bin", "final": True,
    "description": "Everything you ever deleted, and it remembers.",
}

# Folders: how many files inside each desktop folder we look at, and how many
# of them live there as residents (teachers, shops, fighters for hire).
FOLDER_SCAN_LIMIT = 40
FOLDER_RESIDENTS = 6
MAX_FOLDERS = 4


@dataclass
class Fighter:
    item: DesktopItem
    fighter_class: FighterClass
    stats: Stats
    reason: str = ""

    def to_ui_dict(self) -> dict:
        return {
            "name": self.item.filename,
            "class": self.fighter_class.value,
            "hp": self.stats.hp,
            "atk": self.stats.atk,
            "speed": self.stats.speed,
            "description": CLASS_DESCRIPTIONS[self.fighter_class],
            "traits": nlg.interpret_metadata(self.item),
            "metadata": self.item,
        }


@dataclass
class FolderContents:
    item: DesktopItem                       # the folder itself, as it sits on the desktop
    fighters: list = field(default_factory=list)
    items: list = field(default_factory=list)


@dataclass
class Roster:
    fighters: list[Fighter] = field(default_factory=list)
    items: list[ClassificationResult] = field(default_factory=list)
    folders: list[FolderContents] = field(default_factory=list)


def build_roster(desktop_items: Iterable[DesktopItem], read_folders: bool = True) -> Roster:
    """Classify everything once (percentiles are per-scan) and attach stats.
    Desktop folders are opened (one level) to find the files living inside."""
    desktop_items = list(desktop_items)
    results = classify_fighters(desktop_items)

    roster = Roster()
    for result in results.values():
        if result.role == "fighter":
            roster.fighters.append(Fighter(
                item=result.record,
                fighter_class=result.fighter_class,
                stats=base_stats(result.fighter_class, seed=result.record.filename),
                reason=result.reason,
            ))
        else:
            roster.items.append(result)

    roster.fighters.sort(key=lambda f: f.item.filename.lower())

    if read_folders:
        for item in desktop_items:
            if item.is_folder and len(roster.folders) < MAX_FOLDERS:
                inside = build_roster(_peek_folder(item.path), read_folders=False)
                roster.folders.append(FolderContents(item, inside.fighters, inside.items))
    return roster


def _peek_folder(path: Path) -> list[DesktopItem]:
    """The first FOLDER_SCAN_LIMIT files in a folder (no subfolders, no word counting)."""
    items = []
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                item = read_item(entry, extract_icons=True, read_word_counts=False)
                if item is not None and not item.is_folder:
                    items.append(item)
                if len(items) >= FOLDER_SCAN_LIMIT:
                    break
    except OSError:
        pass
    return sorted(items, key=lambda i: i.filename.lower())


def scan_and_build_roster(folders: Optional[list[Path]] = None) -> Roster:
    """Scan the real desktop (or the given folders) and build a roster. Read-only."""
    if folders is None:
        items = scan_desktop()
    else:
        items = []
        for folder in folders:
            items.extend(scan_folder(Path(folder)))
    return build_roster(items)


def choose_lineup(fighters: list[Fighter], size: int = 3, rng: Optional[random.Random] = None) -> list[Fighter]:
    """
    Pick the files offered on the character-select screen: one of each
    class if the desktop has them, then fill any leftover slots.

    With an rng, the files are picked at random, so every visit to the
    screen offers a new lineup. Without one, it's always the biggest file
    of each class (handy for tests).
    """
    if rng is not None:
        pool = list(fighters)
        rng.shuffle(pool)
    else:
        pool = sorted(fighters, key=lambda f: f.item.size_bytes, reverse=True)

    lineup: list[Fighter] = []
    for fighter_class in LINEUP_CLASS_ORDER:
        match = next((f for f in pool if f.fighter_class == fighter_class), None)
        if match is not None and len(lineup) < size:
            lineup.append(match)

    for fighter in pool:
        if len(lineup) >= size:
            break
        if fighter not in lineup:
            lineup.append(fighter)

    return lineup


def pick_enemy(
    fighters: list[Fighter], player: dict, rng: random.Random = random
) -> Optional[dict]:
    """A random scanned fighter to battle, never the file the player picked."""
    player_item = player.get("metadata")
    player_path = getattr(player_item, "path", None)

    candidates = [f for f in fighters if f.item.path != player_path]
    if not candidates:
        return None
    return rng.choice(candidates).to_ui_dict()


def item_to_ui_dict(result: ClassificationResult) -> dict:
    """An item file in the same plain-dict shape the UI uses for fighters."""
    from combat import item_description

    item = {"name": result.record.filename, "role": result.item_role.value, "metadata": result.record}
    item["description"] = item_description(item)
    return item


def plan_run(roster: Roster, player: dict, rng: random.Random = random,
             length: int = RUN_LENGTH) -> dict:
    """
    One run: the lead enemy of each battle (getting stronger through each act
    of 3, with a boss closing every act and the Recycle Bin last), the
    reserve of other desktop files that can join a battle as extra enemies,
    the loot pool, and the folders you can visit.
    Never uses the player's own file as an enemy. A small desktop reuses
    its files so the run is always full length.
    """
    player_path = getattr(player.get("metadata"), "path", None)
    candidates = [f for f in roster.fighters if f.item.path != player_path]
    power = lambda f: f.stats.hp * f.stats.atk * (f.stats.speed + 30)
    wanted = max(0, length - 1)  # the last battle is the Recycle Bin
    if len(candidates) >= wanted:
        picked = rng.sample(candidates, wanted)
    else:
        picked = [candidates[i % len(candidates)] for i in range(wanted)] if candidates else []
    picked.sort(key=power)
    # Within each act the strongest file goes last: that's the act's boss.
    acts = [picked[i:i + BOSS_EVERY] for i in range(0, len(picked), BOSS_EVERY)]
    order = [f for act in acts for f in sorted(act, key=power)]

    enemies = []
    for i, fighter in enumerate(order):
        step = DIFFICULTY_RAMP[min(i, len(DIFFICULTY_RAMP) - 1)]
        boss = (i + 1) % BOSS_EVERY == 0
        enemy = fighter.to_ui_dict()
        enemy["base_hp"], enemy["base_atk"] = enemy["hp"], enemy["atk"]  # full strength, if recruited
        boost = BOSS_STAT_BOOST if boss else 1.0
        enemy["hp"] = max(1, round(enemy["hp"] * step * boost))
        enemy["atk"] = max(1, round(enemy["atk"] * step * boost))
        enemy["difficulty"] = step
        enemy["boss"] = boss
        enemies.append(enemy)
    bin_step = DIFFICULTY_RAMP[min(len(enemies), len(DIFFICULTY_RAMP) - 1)]
    # The bin isn't a file, so the scanner supplies the label its desktop icon
    # has on this PC's language and its real icon; matching "Recycle Bin" by
    # name would only work on English Windows.
    bin_fighter = dict(RECYCLE_BIN, **recycle_bin_fighter_fields())
    enemies.append(dict(bin_fighter, boss=True, difficulty=bin_step,
                        hp=round(RECYCLE_BIN["hp"] * bin_step), atk=round(RECYCLE_BIN["atk"] * bin_step)))

    reserve = [f.to_ui_dict() for f in candidates if f not in picked]
    loot = [item_to_ui_dict(r) for r in roster.items]
    folders = [plan_folder(contents, rng) for contents in roster.folders]
    return {"enemies": enemies, "loot": loot, "reserve": reserve, "folders": folders}


# Every folder is worth a visit: if its real files don't already cover it,
# made-up residents top it up so there's always a Heal for sale, another
# item, a skill teacher and a file for hire. Item names are ones the
# classifier itself calls items (.bak = Heal, .cmd = Grenade, .ini = Equipment).
FOLDER_MAX_RESIDENTS = 7
FILLER_HEALS = ["spare_copy.bak", "autosave_backup.bak", "last_week.bak"]
FILLER_ITEMS = [("quick_fix.cmd", "Grenade"), ("cleanup.cmd", "Grenade"), ("tweaks.ini", "Equipment"),
                ("config.ini", "Equipment")]
FILLER_TEACHERS = [("how_to_fight.txt", "Mage"), ("tutorial.mp4", "Barbarian"), ("cheat_sheet.pdf", "Mage"),
                   ("lecture_slides.pptx", "Mage"), ("speedrun.mkv", "Barbarian")]
FILLER_HIRES = [("intern_notes.txt", "Mage"), ("screenshot.png", "Rogue"), ("setup_helper.exe", "Barbarian"),
                ("mixtape.mp3", "Barbarian"), ("old_save.dat", "Rogue")]


def _filler_fighter(name: str, fighter_class: str) -> dict:
    stats = base_stats(FighterClass(fighter_class), seed=name)
    return {"name": name, "class": fighter_class, "hp": stats.hp, "atk": stats.atk, "speed": stats.speed,
            "description": CLASS_DESCRIPTIONS[FighterClass(fighter_class)], "filler": True}


def _filler_item(name: str, role: str) -> dict:
    from combat import item_description
    item = {"name": name, "role": role, "filler": True}
    item["description"] = item_description(item)
    return item


def plan_folder(contents: FolderContents, rng: random.Random = random) -> dict:
    """
    Who lives in a folder. Item files (and only item files) are for sale.
    Fighter files either teach their special skill or can be hired, about
    half and half. Nobody in a folder is hostile. Made-up residents top the
    folder up so it always has a Heal, another item, a teacher and a hire.
    """
    residents = []
    for result in contents.items:
        if result.item_role.value != "Junk":
            residents.append({"kind": "shop", "data": item_to_ui_dict(result)})
    for i, fighter in enumerate(sorted(contents.fighters, key=lambda f: f.item.filename.lower())):
        residents.append({"kind": "teacher" if i % 2 == 0 else "hire", "data": fighter.to_ui_dict()})
    rng.shuffle(residents)

    def missing(current):
        shops = [r for r in current if r["kind"] == "shop"]
        need = []
        if not any(r["data"].get("role") == "Heal" for r in shops):
            need.append({"kind": "shop", "data": _filler_item(rng.choice(FILLER_HEALS), "Heal")})
        if len(shops) + sum(1 for n in need if n["kind"] == "shop") < 2:
            need.append({"kind": "shop", "data": _filler_item(*rng.choice(FILLER_ITEMS))})
        if not any(r["kind"] == "teacher" for r in current):
            need.append({"kind": "teacher", "data": _filler_fighter(*rng.choice(FILLER_TEACHERS))})
        if not any(r["kind"] == "hire" for r in current):
            need.append({"kind": "hire", "data": _filler_fighter(*rng.choice(FILLER_HIRES))})
        return need

    kept = residents[:FOLDER_MAX_RESIDENTS]
    fillers = missing(kept)
    while kept and len(kept) + len(fillers) > FOLDER_MAX_RESIDENTS:
        # make room: drop a real resident of the most common kind
        kinds = [r["kind"] for r in kept]
        crowded = max(set(kinds), key=kinds.count)
        kept.remove(next(r for r in reversed(kept) if r["kind"] == crowded))
        fillers = missing(kept)
    # same files never show up twice (a made-up name could match a real one)
    names = {r["data"]["name"] for r in kept}
    fillers = [f for f in fillers if f["data"]["name"] not in names]
    order = {"shop": 0, "teacher": 1, "hire": 2}
    final = sorted(kept + fillers, key=lambda r: order[r["kind"]])
    folder = contents.item
    return {"name": folder.filename, "residents": final,
            "data": {"name": folder.filename, "class": "", "metadata": folder}}


RECENT_LINES = 2  # a fighter won't repeat any of its last this-many lines (when it has others)


def make_dialogue_provider() -> Callable[[str, dict], str]:
    """
    The function the UI calls for every line of dialogue:
        provider(situation, fighter_dict) -> str
    `situation` is one of the strings in nlg.situations.

    The NLG always prefers its most specific lines (class + trait), and some
    of those lists hold a single line - so a big Barbarian would say the
    exact same thing every time it's hit. This remembers each fighter's last
    couple of lines: on a repeat it asks again, then falls back to the class's own
    (bigger) pool of lines for that situation.
    """
    recent: dict = {}  # fighter name -> its last RECENT_LINES lines

    def provide(situation: str, fighter: dict) -> str:
        name = fighter.get("name", "")
        metadata = fighter.get("metadata") or {
            "name": name,
            "extension": Path(name).suffix,
        }
        fighter_class = fighter.get("class")
        said = recent.setdefault(name, [])
        line = nlg.generate_dialogue(metadata, situation, fighter_class)
        for _ in range(3):
            if line not in said:
                break
            line = nlg.generate_dialogue(metadata, situation, fighter_class)
        for _ in range(4):  # still a repeat: use the class's wider pool of lines
            if line not in said:
                break
            line = nlg.generate_dialogue({"name": "", "extension": ""}, situation, fighter_class)
        said.append(line)
        del said[:-RECENT_LINES]
        return line

    return provide
