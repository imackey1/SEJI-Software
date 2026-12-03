"""
combat - Desktop Warfare's battle rules.

Pure Python (no pygame), so it can be tested and tuned without a window.

    from combat import Run
    run = Run(player_dict, enemy_dicts, loot=item_dicts, reserve=extra_enemy_dicts, folders=folder_dicts)
    battle = run.start_next_battle()           # your team vs a group of enemies
    for fighter in battle.turn_order():        # one round, fastest first
        action = run.act(fighter, "attack")    # or "recruit", or ("item", item)
    battle.end_round()
"""

from .engine import (
    MANA_MAX,
    INVENTORY_SIZE,
    ITEM_DESCRIPTIONS,
    LOW_HP_FRACTION,
    TEAM_SIZE,
    Action,
    Battle,
    Combatant,
    Folder,
    Hit,
    RecruitmentCheck,
    Resident,
    Run,
    compatibility,
    crit_chance,
    dodge_chance,
    item_description,
)
from .skills import SKILLS, Skill, file_family, native_skill_key, skill_for

__all__ = [
    "MANA_MAX", "INVENTORY_SIZE", "ITEM_DESCRIPTIONS", "LOW_HP_FRACTION", "TEAM_SIZE",
    "Action", "Battle", "Combatant", "Folder", "Hit", "RecruitmentCheck", "Resident", "Run",
    "SKILLS", "Skill", "compatibility", "crit_chance", "dodge_chance", "file_family",
    "item_description", "native_skill_key", "skill_for",
]
