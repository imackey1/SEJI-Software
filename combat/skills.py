"""
skills.py
---------
Every file has a special skill, decided by what KIND of file it is. A
video fights differently from a spreadsheet or an installer, even when
they're the same class.

How a skill gets used: each basic attack fills the file's mana meter
(combat/engine.py: MANA_GAIN). When the meter is full, that file's next
attack is its special skill instead, and the meter empties.

Skills can also be learned: a teammate you let go can teach you theirs,
and some files living in folders teach theirs for gold. A learned skill
replaces the fighter's own (stored as fighter["skill"]).

Pure Python, no pygame. Tune numbers here.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from nlg import dialogue_library

@dataclass(frozen=True)
class Skill:
    key: str
    name: str
    family: str          # the kind of file it belongs to ("video", "executable", ...)
    effect: str          # what it does - see Battle._use_skill in engine.py
    power: float         # ATK multiplier for damage, or a fraction of max HP for heals/shields
    description: str
    hits: int = 1        # for "multi"
    burn_rounds: int = 0  # for "burn"
    bonus: int = 0       # for "rally": +ATK for the rest of the battle

    def callout(self, rng: random.Random, actor: str, target: str = "") -> str:
        lines = dialogue_library.SKILL_CALLOUTS[self.key]
        return rng.choice(lines).format(actor=actor, target=target)


SKILLS = {
    # --- video: fast flurries
    "buffering_barrage": Skill(
        "buffering_barrage", "Buffering Barrage", "video", "multi", 0.6,
        "Hits 3 times in a row", hits=3),

    # --- images: dazzle
    "flash_photo": Skill(
        "flash_photo", "Flash Photo", "image", "blind", 1.1,
        "Damage + the target's next attack misses"),

    # --- audio: hits everyone
    "bass_drop": Skill(
        "bass_drop", "Bass Drop", "audio", "aoe", 0.8,
        "Damages every enemy"),

    # --- word documents: support
    "track_changes": Skill(
        "track_changes", "Track Changes", "document", "heal_team", 0.22,
        "Heals the whole team 22% of their max HP"),
        
    # --- PDFs: protect
    "read_only": Skill(
        "read_only", "Read-Only", "pdf", "shield", 0.30,
        "Shields the whole team (30% of this file's max HP)"),

    # --- spreadsheets: errors that spread
    "div_zero": Skill(
        "div_zero", "#DIV/0!", "spreadsheet", "burn", 0.9,
        "Damage + burns for 3 rounds", burn_rounds=3),

    # --- presentations: rally
    "keynote": Skill(
        "keynote", "Keynote Speech", "presentation", "rally", 0.0,
        "Whole team +6 ATK for the rest of the battle", bonus=6),

    # --- plain text: one huge hit, bigger the more it has to say
    "wall_of_text": Skill(
        "wall_of_text", "Wall of Text", "text", "wall", 1.5,
        "Big hit - stronger the more words the file has"),

    # --- programs/installers: finishers
    "execute": Skill(
        "execute", "Execute", "executable", "execute", 1.5,
        "Big hit - double damage if the target is below 35% HP"),

    # --- archives: explosive
    "zip_bomb": Skill(
        "zip_bomb", "Zip Bomb", "archive", "aoe", 0.95,
        "Damages every enemy"),

    # --- code: freeze
    "infinite_loop": Skill(
        "infinite_loop", "Infinite Loop", "code", "stun", 0.9,
        "Damage + the target loses its next action"),

    # --- data blobs: leech
    "corrupt": Skill(
        "corrupt", "Corrupt Data", "data", "drain", 1.2,
        "Damage, and heals itself for 60% of it"),
        
    # --- the final boss
    "empty_bin": Skill(
        "empty_bin", "Empty Recycle Bin", "recycle", "aoe", 1.15,
        "Hits your whole team"),

    # --- class fallbacks, for file types not listed above
    "overwrite": Skill(
        "overwrite", "Overwrite", "Barbarian", "strike", 1.9,
        "One massive hit"),

    "defragment": Skill(
        "defragment", "Defragment", "Mage", "heal_team", 0.18,
        "Heals the whole team 18% of their max HP"),

    "backstab": Skill(
        "backstab", "Backstab", "Rogue", "crit", 1.3,
        "A guaranteed critical hit"),
}

# Which kind of file each extension is. Anything not listed falls back to
# its class's skill (Barbarian: Overwrite, Mage: Defragment, Rogue: Backstab).
FAMILY_EXTENSIONS = {
    "video": {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".webm", ".m4v"},
    "image": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".psd", ".svg", ".ico", ".tif", ".tiff"},
    "audio": {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac"},
    "document": {".doc", ".docx", ".rtf", ".odt", ".pages"},
    "pdf": {".pdf"},
    "spreadsheet": {".xlsx", ".xls", ".csv", ".ods", ".numbers"},
    "presentation": {".ppt", ".pptx", ".key", ".odp"},
    "text": {".txt", ".md"},
    "executable": {".exe", ".msi", ".app", ".dmg", ".com"},
    "archive": {".zip", ".rar", ".7z", ".tar", ".gz", ".iso"},
    "code": {".py", ".js", ".ts", ".java", ".cpp", ".c", ".cs", ".html", ".css", ".php", ".rb", ".go"},
    "data": {".dat", ".bin", ".db", ".sqlite", ".url"},
}
FAMILY_SKILL = {
    "video": "buffering_barrage", "image": "flash_photo", "audio": "bass_drop",
    "document": "track_changes", "pdf": "read_only", "spreadsheet": "div_zero",
    "presentation": "keynote", "text": "wall_of_text", "executable": "execute",
    "archive": "zip_bomb", "code": "infinite_loop", "data": "corrupt",
}
CLASS_SKILL = {"Barbarian": "overwrite", "Mage": "defragment", "Rogue": "backstab"}
_EXT_FAMILY = {ext: family for family, exts in FAMILY_EXTENSIONS.items() for ext in exts}


def file_family(name: str) -> str:
    """'video', 'spreadsheet', ... or '' if the extension isn't one we know."""
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name.strip(".") else ""
    return _EXT_FAMILY.get(ext, "")


def native_skill_key(fighter: dict) -> str:
    """The skill a file is born with: from its file type, else its class."""
    family = file_family(str(fighter.get("name", "")))
    if family:
        return FAMILY_SKILL[family]
    return CLASS_SKILL.get(str(fighter.get("class", "")), "overwrite")


def skill_for(fighter: dict) -> Skill:
    """The skill this fighter uses now: a learned one if it has one, otherwise its own."""
    return SKILLS.get(fighter.get("skill") or "", None) or SKILLS[native_skill_key(fighter)]
