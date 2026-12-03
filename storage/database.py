"""
database.py
-----------
Desktop Warfare's database: one SQLite file (~/.desktop_warfare/desktop_warfare.db).

SQLite ships with Python, needs no server and keeps everything in a single
file next to the player's other game data, so the game still installs with
one `pip install pygame`.

What's stored (see the ERD in the project docs):

    player            who is playing (a profile; "Guest" play isn't saved)
    settings          that player's SETTINGS-screen choices
    run               one attempt at the nine battles
    file_scan         each desktop file that took part in a run
    fighter           a file that became a Barbarian / Mage / Rogue
    item              a file that became Equipment / Grenade / Heal / Junk
    roster_member     who was on your team, how they joined, when they left
    inventory_slot    items you picked up, and whether you used them
    battle            each of the nine battles and how it ended
    battle_event      every attack, special, item and knockout, in order
    recruitment_check every recruit attempt: chance, dice roll, result

Only file NAMES and metadata are stored - never a full path or a file's contents.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

DB_FILE = Path.home() / ".desktop_warfare" / "desktop_warfare.db"

ROLE_PLAYER = "player"
NAME_MAX = 16

SCHEMA = """
CREATE TABLE IF NOT EXISTS player (
    player_id       INTEGER PRIMARY KEY,
    name            TEXT NOT NULL UNIQUE COLLATE NOCASE,
    role            TEXT NOT NULL DEFAULT 'player',
    created_at      TEXT NOT NULL,
    last_played_at  TEXT
);
CREATE TABLE IF NOT EXISTS settings (
    player_id       INTEGER PRIMARY KEY REFERENCES player(player_id) ON DELETE CASCADE,
    play_on         TEXT NOT NULL,
    hide_windows    INTEGER NOT NULL,
    auto            INTEGER NOT NULL,
    speed           TEXT NOT NULL,
    speech          TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run (
    run_id          INTEGER PRIMARY KEY,
    player_id       INTEGER NOT NULL REFERENCES player(player_id) ON DELETE CASCADE,
    starting_file   TEXT NOT NULL,
    started_at      TEXT NOT NULL,
    ended_at        TEXT,
    status          TEXT NOT NULL DEFAULT 'in_progress',   -- in_progress / won / lost / quit
    battles_won     INTEGER NOT NULL DEFAULT 0,
    gold            INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS file_scan (
    file_scan_id    INTEGER PRIMARY KEY,
    run_id          INTEGER NOT NULL REFERENCES run(run_id) ON DELETE CASCADE,
    file_name       TEXT NOT NULL,
    extension       TEXT,
    size_bytes      INTEGER,
    word_count      INTEGER,
    is_hidden       INTEGER NOT NULL DEFAULT 0,
    is_system       INTEGER NOT NULL DEFAULT 0,
    scanned_at      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fighter (
    fighter_id      INTEGER PRIMARY KEY,
    file_scan_id    INTEGER NOT NULL REFERENCES file_scan(file_scan_id) ON DELETE CASCADE,
    class           TEXT NOT NULL,
    max_hp          INTEGER NOT NULL,
    atk             INTEGER NOT NULL,
    speed           INTEGER NOT NULL,
    traits          TEXT,
    is_boss         INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS item (
    item_id         INTEGER PRIMARY KEY,
    file_scan_id    INTEGER NOT NULL REFERENCES file_scan(file_scan_id) ON DELETE CASCADE,
    role            TEXT NOT NULL,
    description     TEXT
);
CREATE TABLE IF NOT EXISTS roster_member (
    roster_member_id INTEGER PRIMARY KEY,
    run_id          INTEGER NOT NULL REFERENCES run(run_id) ON DELETE CASCADE,
    fighter_id      INTEGER NOT NULL REFERENCES fighter(fighter_id) ON DELETE CASCADE,
    joined_how      TEXT NOT NULL,                          -- start / joined
    joined_battle   INTEGER NOT NULL,
    left_battle     INTEGER
);
CREATE TABLE IF NOT EXISTS inventory_slot (
    inventory_slot_id INTEGER PRIMARY KEY,
    run_id          INTEGER NOT NULL REFERENCES run(run_id) ON DELETE CASCADE,
    item_id         INTEGER NOT NULL REFERENCES item(item_id) ON DELETE CASCADE,
    picked_up_battle INTEGER NOT NULL,
    consumed        INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS battle (
    battle_id       INTEGER PRIMARY KEY,
    run_id          INTEGER NOT NULL REFERENCES run(run_id) ON DELETE CASCADE,
    battle_number   INTEGER NOT NULL,
    is_boss         INTEGER NOT NULL DEFAULT 0,
    is_final        INTEGER NOT NULL DEFAULT 0,
    enemies         TEXT NOT NULL,
    started_at      TEXT NOT NULL,
    ended_at        TEXT,
    outcome         TEXT,                                   -- won / lost / quit
    gold_won        INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS battle_event (
    battle_event_id INTEGER PRIMARY KEY,
    battle_id       INTEGER NOT NULL REFERENCES battle(battle_id) ON DELETE CASCADE,
    sequence_no     INTEGER NOT NULL,
    actor_fighter_id INTEGER REFERENCES fighter(fighter_id) ON DELETE SET NULL,
    event_type      TEXT NOT NULL,                          -- attack / skill / item / burn / stunned / knockout ...
    target_name     TEXT,
    damage_amount   INTEGER NOT NULL DEFAULT 0,
    text            TEXT
);
CREATE TABLE IF NOT EXISTS recruitment_check (
    recruitment_check_id INTEGER PRIMARY KEY,
    battle_id       INTEGER NOT NULL REFERENCES battle(battle_id) ON DELETE CASCADE,
    enemy_fighter_id INTEGER REFERENCES fighter(fighter_id) ON DELETE SET NULL,
    recruiter       TEXT,
    enemy_hp_pct    INTEGER NOT NULL,
    compatibility   REAL NOT NULL,
    chance_pct      INTEGER NOT NULL,
    roll_value      INTEGER NOT NULL,
    success         INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_run_player ON run(player_id);
CREATE INDEX IF NOT EXISTS idx_battle_run ON battle(run_id);
CREATE INDEX IF NOT EXISTS idx_event_battle ON battle_event(battle_id);
"""

TABLES = ("player", "settings", "run", "file_scan", "fighter", "item", "roster_member",
          "inventory_slot", "battle", "battle_event", "recruitment_check")


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Database:
    """A thin wrapper over the SQLite file: profiles, settings, and the run records."""

    def __init__(self, path=DB_FILE):
        self.path = Path(path) if str(path) != ":memory:" else path
        if isinstance(self.path, Path):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self):
        self.conn.close()

    def _insert(self, sql, params) -> int:
        cursor = self.conn.execute(sql, params)
        self.conn.commit()
        return cursor.lastrowid

    def _update(self, sql, params):
        self.conn.execute(sql, params)
        self.conn.commit()

    # ------------------------------------------------------------ players ("logging in")
    def players(self) -> list:
        """Every profile, most recently played first, with a run count and wins."""
        return [dict(row) for row in self.conn.execute(
            """SELECT p.player_id, p.name, p.role, p.created_at, p.last_played_at,
                      COUNT(r.run_id) AS runs,
                      COALESCE(SUM(r.status = 'won'), 0) AS wins
               FROM player p LEFT JOIN run r ON r.player_id = p.player_id
               GROUP BY p.player_id
               ORDER BY COALESCE(p.last_played_at, p.created_at) DESC, p.player_id DESC""")]

    def create_player(self, name: str) -> int:
        """Make a profile. Raises ValueError for an empty or taken name."""
        name = " ".join(name.split())[:NAME_MAX]
        if not name or name.lower() == "guest":
            raise ValueError("Pick a name (and not \"Guest\").")
        try:
            return self._insert("INSERT INTO player (name, role, created_at) VALUES (?, ?, ?)",
                                (name, ROLE_PLAYER, now()))
        except sqlite3.IntegrityError:
            raise ValueError(f"\"{name}\" is already taken.") from None

    def get_player(self, player_id: int) -> Optional[dict]:
        row = self.conn.execute("SELECT * FROM player WHERE player_id = ?", (player_id,)).fetchone()
        return dict(row) if row else None

    def log_in(self, player_id: int) -> dict:
        self._update("UPDATE player SET last_played_at = ? WHERE player_id = ?", (now(), player_id))
        return self.get_player(player_id)

    def delete_player(self, player_id: int):
        self._update("DELETE FROM player WHERE player_id = ?", (player_id,))

    # ------------------------------------------------------------ settings
    def load_settings(self, player_id: int) -> Optional[dict]:
        row = self.conn.execute("SELECT * FROM settings WHERE player_id = ?", (player_id,)).fetchone()
        if row is None:
            return None
        return {"play_on": row["play_on"], "hide_windows": bool(row["hide_windows"]), "auto": bool(row["auto"]),
                "speed": row["speed"], "speech": row["speech"]}

    def save_settings(self, player_id: int, prefs: dict):
        self._update("""INSERT INTO settings (player_id, play_on, hide_windows, auto, speed, speech)
                        VALUES (?, ?, ?, ?, ?, ?)
                        ON CONFLICT(player_id) DO UPDATE SET play_on = excluded.play_on,
                          hide_windows = excluded.hide_windows, auto = excluded.auto,
                          speed = excluded.speed, speech = excluded.speech""",
                     (player_id, prefs["play_on"], int(prefs["hide_windows"]), int(prefs["auto"]),
                      prefs["speed"], prefs["speech"]))

    # ------------------------------------------------------------ runs
    def start_run(self, player_id: int, starting_file: str) -> int:
        return self._insert("INSERT INTO run (player_id, starting_file, started_at) VALUES (?, ?, ?)",
                            (player_id, starting_file, now()))

    def finish_run(self, run_id: int, status: str, battles_won: int, gold: int):
        self._update("""UPDATE run SET status = ?, battles_won = ?, gold = ?, ended_at = ?
                        WHERE run_id = ? AND status = 'in_progress'""",
                     (status, battles_won, gold, now(), run_id))

    def add_file(self, run_id: int, data: dict) -> int:
        meta = data.get("metadata")
        name = data.get("name", "?")
        return self._insert(
            """INSERT INTO file_scan (run_id, file_name, extension, size_bytes, word_count, is_hidden,
                                      is_system, scanned_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (run_id, name, getattr(meta, "extension", None) or Path(name).suffix.lower() or None,
             getattr(meta, "size_bytes", None), getattr(meta, "word_count", None),
             int(bool(getattr(meta, "is_hidden", False))), int(bool(getattr(meta, "is_system", False))), now()))

    def add_fighter(self, run_id: int, data: dict) -> int:
        scan_id = self.add_file(run_id, data)
        return self._insert(
            "INSERT INTO fighter (file_scan_id, class, max_hp, atk, speed, traits, is_boss) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (scan_id, data.get("class", "?"), int(data.get("hp", 0)), int(data.get("atk", 0)),
             int(data.get("speed", 0)), ", ".join(data.get("traits") or []) or None,
             int(bool(data.get("boss") or data.get("final")))))

    def add_item(self, run_id: int, data: dict) -> int:
        scan_id = self.add_file(run_id, data)
        return self._insert("INSERT INTO item (file_scan_id, role, description) VALUES (?, ?, ?)",
                            (scan_id, data.get("role", "?"), data.get("description")))

    def join_team(self, run_id: int, fighter_id: int, how: str, battle_number: int) -> int:
        return self._insert("""INSERT INTO roster_member (run_id, fighter_id, joined_how, joined_battle)
                               VALUES (?, ?, ?, ?)""", (run_id, fighter_id, how, battle_number))

    def leave_team(self, roster_member_id: int, battle_number: int):
        self._update("UPDATE roster_member SET left_battle = ? WHERE roster_member_id = ?",
                     (battle_number, roster_member_id))

    def pick_up(self, run_id: int, item_id: int, battle_number: int) -> int:
        return self._insert("""INSERT INTO inventory_slot (run_id, item_id, picked_up_battle)
                               VALUES (?, ?, ?)""", (run_id, item_id, battle_number))

    def consume(self, inventory_slot_id: int):
        self._update("UPDATE inventory_slot SET consumed = 1 WHERE inventory_slot_id = ?", (inventory_slot_id,))

    def start_battle(self, run_id: int, number: int, enemies: list, is_boss: bool, is_final: bool) -> int:
        return self._insert("""INSERT INTO battle (run_id, battle_number, is_boss, is_final, enemies, started_at)
                               VALUES (?, ?, ?, ?, ?, ?)""",
                            (run_id, number, int(is_boss), int(is_final), ", ".join(enemies), now()))

    def finish_battle(self, battle_id: int, outcome: str, gold: int):
        self._update("""UPDATE battle SET outcome = ?, gold_won = ?, ended_at = ?
                        WHERE battle_id = ? AND outcome IS NULL""", (outcome, gold, now(), battle_id))

    def add_event(self, battle_id: int, sequence_no: int, actor_fighter_id: Optional[int], event_type: str,
                  target_name: Optional[str], damage: int, text: str) -> int:
        return self._insert("""INSERT INTO battle_event (battle_id, sequence_no, actor_fighter_id, event_type,
                                                         target_name, damage_amount, text)
                               VALUES (?, ?, ?, ?, ?, ?, ?)""",
                            (battle_id, sequence_no, actor_fighter_id, event_type, target_name, damage, text))

    def add_recruitment_check(self, battle_id: int, enemy_fighter_id: Optional[int], check) -> int:
        return self._insert(
            """INSERT INTO recruitment_check (battle_id, enemy_fighter_id, recruiter, enemy_hp_pct, compatibility,
                                              chance_pct, roll_value, success) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (battle_id, enemy_fighter_id, check.recruiter, check.enemy_hp_pct, check.compatibility,
             check.compatibility_pct, check.roll_value, int(check.success)))

    # ------------------------------------------------------------ reading it back (RECORDS screen)
    def history(self, player_id: int, limit: int = 8) -> list:
        """A player's most recent runs, each with its recruit and event counts."""
        return [dict(row) for row in self.conn.execute(
            """SELECT r.run_id, r.starting_file, r.started_at, r.status, r.battles_won, r.gold,
                      (SELECT COUNT(*) FROM recruitment_check c JOIN battle b ON b.battle_id = c.battle_id
                        WHERE b.run_id = r.run_id AND c.success = 1) AS recruits,
                      (SELECT COUNT(*) FROM battle_event e JOIN battle b ON b.battle_id = e.battle_id
                        WHERE b.run_id = r.run_id) AS events
               FROM run r WHERE r.player_id = ?
               ORDER BY r.run_id DESC LIMIT ?""", (player_id, limit))]

    def stats(self, player_id: int) -> dict:
        """Lifetime totals for one player."""
        row = self.conn.execute(
            """SELECT COUNT(*) AS runs, COALESCE(SUM(status = 'won'), 0) AS wins,
                      COALESCE(MAX(battles_won), 0) AS best_battles, COALESCE(MAX(gold), 0) AS best_gold
               FROM run WHERE player_id = ? AND status != 'in_progress'""", (player_id,)).fetchone()
        recruits = self.conn.execute(
            """SELECT COUNT(*) AS tries, COALESCE(SUM(c.success), 0) AS joined
               FROM recruitment_check c JOIN battle b ON b.battle_id = c.battle_id
               JOIN run r ON r.run_id = b.run_id WHERE r.player_id = ?""", (player_id,)).fetchone()
        favorite = self.conn.execute(
            """SELECT f.class, COUNT(*) AS n FROM roster_member m JOIN fighter f ON f.fighter_id = m.fighter_id
               JOIN run r ON r.run_id = m.run_id WHERE r.player_id = ?
               GROUP BY f.class ORDER BY n DESC LIMIT 1""", (player_id,)).fetchone()
        return {**dict(row), "recruit_tries": recruits["tries"], "recruits": recruits["joined"],
                "favorite_class": favorite["class"] if favorite else None}

    def counts(self) -> dict:
        """How many rows each table holds (shown on the RECORDS screen)."""
        return {table: self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in TABLES}


def open_database(path=None) -> Optional[Database]:
    """The game's database, or None if it can't be opened (the game then plays without saving)."""
    try:
        return Database(path or DB_FILE)
    except (sqlite3.Error, OSError) as error:
        print(f"Couldn't open the save file ({error}). Playing without saving.")
        return None
