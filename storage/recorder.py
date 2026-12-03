"""
recorder.py
-----------
Writes one run into the database while it's played.

The battle screen calls these at a few moments (a battle starts, an action
lands, a battle ends, the team or inventory changes). It never reads from
here, and a database error never stops the game: BattleScreen._record
catches it, warns once, and the fight goes on unsaved.
"""

from __future__ import annotations

from .database import Database


class RunRecorder:
    def __init__(self, db: Database, player_id: int):
        self.db = db
        self.player_id = player_id
        self.run_id = None
        self.battle_id = None
        self.battle_number = 0
        self.sequence = 0
        self.battles_won = 0
        self.finished = False
        self.fighters = {}      # file name -> fighter_id (each file is stored once per run)
        self.items = {}         # file name -> item_id
        self.roster = {}        # id(combatant) -> (combatant, roster_member_id)
        self.inventory = {}     # id(item dict) -> (item dict, inventory_slot_id)

    # ------------------------------------------------------------ ids
    def fighter_id(self, data: dict) -> int:
        name = data.get("name", "?")
        if name not in self.fighters:
            self.fighters[name] = self.db.add_fighter(self.run_id, data)
        return self.fighters[name]

    def item_id(self, data: dict) -> int:
        name = data.get("name", "?")
        if name not in self.items:
            self.items[name] = self.db.add_item(self.run_id, data)
        return self.items[name]

    # ------------------------------------------------------------ the run
    def start(self, run):
        self.run_id = self.db.start_run(self.player_id, run.team[0].name)
        self.sync(run)

    def start_battle(self, run):
        self.battle_number = run.battle_number
        self.sync(run)
        for enemy in run.battle.enemies:
            self.fighter_id(enemy.data)
        self.battle_id = self.db.start_battle(self.run_id, run.battle_number, [e.name for e in run.battle.enemies],
                                              run.is_boss_battle, bool(run.battle.enemies[0].data.get("final")))
        self.sequence = 0

    def action(self, action):
        """One attack / special / item / recruit attempt, plus any knockouts it caused."""
        if self.battle_id is None:
            return
        target = action.target.name if action.target is not None else None
        damage = sum(hit.amount for hit in action.hits if hit.kind in ("hit", "crit"))
        self.sequence += 1
        self.db.add_event(self.battle_id, self.sequence, self.fighter_id(action.actor.data), action.kind,
                          target, damage, action.message or action.callout)
        if action.check is not None and action.kind in ("recruit", "refused"):
            self.db.add_recruitment_check(self.battle_id, self.fighter_id(action.target.data), action.check)
        for hit in action.hits:
            if hit.knocked_out:
                self.sequence += 1
                self.db.add_event(self.battle_id, self.sequence, self.fighter_id(hit.target.data), "knockout",
                                  hit.target.name, 0, f"{hit.target.name} is knocked out!")

    def sync(self, run):
        """Bring the team and the inventory up to date (joins, departures, pick-ups, items used)."""
        current = {id(member): member for member in run.team}
        for key, member in current.items():
            if key not in self.roster:
                how = "start" if not self.roster and member.is_player else "joined"
                roster_id = self.db.join_team(self.run_id, self.fighter_id(member.data), how, self.battle_number)
                self.roster[key] = (member, roster_id)
        for key, (member, roster_id) in list(self.roster.items()):
            if current.get(key) is not member:
                self.db.leave_team(roster_id, self.battle_number)
                del self.roster[key]
        held = {id(item): item for item in list(run.inventory) + list(run.equipped)}
        for key, item in held.items():
            if key not in self.inventory:
                slot = self.db.pick_up(self.run_id, self.item_id(item), self.battle_number)
                self.inventory[key] = (item, slot)
        for key, (item, slot) in list(self.inventory.items()):
            if held.get(key) is not item:
                self.db.consume(slot)
                del self.inventory[key]

    def finish_battle(self, run, won: bool):
        if self.battle_id is None:
            return
        if won:
            self.battles_won += 1
        self.db.finish_battle(self.battle_id, "won" if won else "lost", run.last_reward if won else 0)
        self.sync(run)
        if not won:
            self.finish_run(run, "lost")

    def finish_run(self, run, status: str):
        if self.finished or self.run_id is None:
            return
        self.finished = True
        if status == "quit" and self.battle_id is not None:
            self.db.finish_battle(self.battle_id, "quit", 0)  # only if that battle hadn't ended yet
        self.db.finish_run(self.run_id, status, self.battles_won, run.gold)
