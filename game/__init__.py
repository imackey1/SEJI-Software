"""
game
----
Glue between the four modules. Nothing here re-decides anything another
module owns. It only connects them:

    scanner.scan_desktop()                      -> DesktopItems
    classes_loot_equipment.classify_fighters()  -> fighter / item roles
    game.stats.base_stats()                     -> hp / atk / speed  (placeholder numbers)
    game.roster.plan_run()                      -> the enemies + loot for one run
    combat.Run                                  -> the battle rules
    nlg.generate_dialogue()                     -> battle lines
    ui.main.run()                               -> pygame screens
"""

from .roster import (
    RECYCLE_BIN,
    RUN_LENGTH,
    Fighter,
    FolderContents,
    Roster,
    build_roster,
    choose_lineup,
    item_to_ui_dict,
    make_dialogue_provider,
    pick_enemy,
    plan_folder,
    plan_run,
    scan_and_build_roster,
)
from .stats import Stats, base_stats

__all__ = [
    "RECYCLE_BIN",
    "RUN_LENGTH",
    "Fighter",
    "FolderContents",
    "Roster",
    "Stats",
    "base_stats",
    "build_roster",
    "choose_lineup",
    "item_to_ui_dict",
    "make_dialogue_provider",
    "pick_enemy",
    "plan_folder",
    "plan_run",
    "scan_and_build_roster",
]
