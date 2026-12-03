# Desktop Warfare

The software developed by SEJI for GSU's Software Engineering class. Desktop Warfare is a roguelike that turns the files on your Windows desktop into fighters and items. A big video becomes a Barbarian, a long essay becomes a Mage, a hidden file becomes a Rogue, and they talk trash to each other while they fight.

## How the pieces connect

```
scanner  ->  classes_loot_equipment  ->  game (stats + run plan)  ->  ui (screens + animation)
                                              |                          |          |
                                             nlg (dialogue)          combat     storage (SQLite database)
```

| Folder | What it does | Branch / owner |
|---|---|---|
| `scanner/` | Reads the desktop: names, sizes, flags, dates, icons, word counts. Never changes anything. | `metadata-reader` |
| `classes_loot_equipment/` | Decides fighter (Barbarian / Mage / Rogue) or item (Equipment / Grenade / Heal / Junk). | `classes-loot-equipment` |
| `nlg/` | Generates dialogue from a file's metadata and the battle situation. | `natural-language-generator` |
| `ui/` | pygame screens: main menu, character select, and the animated battle screen. | `ui-ux` |
| `desktop/` | Desktop mode: moves your real desktop icons into the fight and puts them back afterward, plus the see-through overlay window. Windows only. | `desktop-mode` |
| `combat/` | Battle rules: team vs enemy groups in rounds, mana and special skills per file type (`combat/skills.py`), items, gold, recruiting, folders. Pure Python, no pygame. | `combat-system` |
| `storage/` | The SQLite database (`~/.desktop_warfare/desktop_warfare.db`): player profiles, each player's settings, and every run, battle, battle event and recruit roll. | `main` |
| `game/` + `run_game.py` | Glue that connects the four modules, plus placeholder stats. | `main` |

There's one record type for the whole project: `scanner.DesktopItem`. Every module reads it directly, so nobody needs to convert between file-record classes.

## Setup

Python 3.10 or newer.

```
pip install -r requirements.txt
```

## Run

From this folder (the project root):

```
python run_game.py                          # scans your desktop and fights ON it (Windows)
python run_game.py --window                 # the same game in a normal window
python run_game.py --folder "C:\some\folder"  # scans a test folder instead
python run_game.py --demo                   # no scan, demo characters
```

### Desktop mode (the default)

The menus open in the normal game window. When a fight starts, the game turns into a see-through layer over your whole screen:

- **Your real icons fight.** Every fighter's actual desktop icon - your whole team and the whole enemy group - slides out of its spot into the arena, lunges at its target, and gets knocked back. Names, HP and mana bars, speech bubbles, damage numbers and the controls float over your desktop.
- **Other windows step aside.** Your real icons live on the desktop, under every open window, so when a fight starts the game minimizes the other windows (terminal, browser, Explorer) and brings them back exactly as they were afterward. Settings can turn this off.
- **Everything goes back.** Before the first icon moves, the position of every icon on your desktop is saved (and a dated copy kept in your home folder, `.desktop_warfare/layout_backups`). When the fight ends, every icon is checked against that snapshot and put back, even if Windows renumbered its icons mid-fight (a download landing, OneDrive syncing), two icons share a name, or Windows placed an icon a few pixels off. If the game crashes or its console window is closed, the next launch (desktop or window mode) finishes the job. Files are never opened, changed, or deleted; only icon positions move.
- **Icons look wrong anyway?** `python run_game.py --restore-icons` puts every icon back to the layout saved before the most recent fight.
- **If icons can't move,** for example when "Auto arrange icons" is on (right-click the desktop > View), or a fighter isn't on the desktop, the fight still happens on the desktop using a copy of that icon.
- **Requirements:** Windows with 64-bit Python. Anywhere else (or with `--window`), the game opens in the normal window.

Each module can also run by itself:

```
python preview.py                         # scanner icon preview window
python -m classes_loot_equipment.demo     # prints what every desktop file becomes
python -m ui.main                         # UI with demo characters
```

Always run from the project root with `python -m ...`. Running a file directly from inside its folder breaks the imports.

## Playing

A run is **9 battles** in three acts of three, against files from your own desktop:

| Act | Battles | Boss (3rd battle of the act) |
|---|---|---|
| 1 | 1, 2, **3** | the strongest file of the act, with +30% HP and ATK |
| 2 | 4, 5, **6** | the strongest file of the act, with +30% HP and ATK |
| 3 | 7, 8, **9** | **the Recycle Bin** - your real Recycle Bin icon comes out to fight. Its skill, *Empty Recycle Bin*, hits your whole team, and it can't be recruited. |

**There's no healing between battles.** HP and knocked-out teammates carry straight over. The only ways to heal are Heal items (loot, or bought in folders) and healing skills (Word docs' *Track Changes*, Mages' *Defragment*, data files' *Corrupt Data*). **Beating a boss** is the exception: it fully heals your team and gets everyone back on their feet.

**Team vs group.** Your whole team (up to 3 files) fights at once, against a group of enemies: one fewer than you have fighters standing (never fewer than one), or the full count in a boss battle. Each of your fighters is **linked** to one enemy (the lines across the arena), and its attacks always go to that enemy; if it falls, the fighter moves on to the next one.

**Rounds.** Each round you plan a move for every fighter in turn: **ATTACK** (Space), **RECRUIT** (R) or **USE ITEM**. The fighter being planned is outlined in yellow; click one of your fighters to re-plan it. Once everyone has a move, the round plays out: every fighter on both sides acts in Speed order.

**Mana and special skills.** Every basic attack fills the purple mana meter (3 attacks; Mages 2). When it's full, the ATTACK button turns into that file's special skill, and its next attack uses it: a banner shows the skill, and the file shouts its own line. Enemies have skills too. Skills depend on the kind of file:

| File type | Skill | What it does |
|---|---|---|
| Video | Buffering Barrage | 3 hits in a row |
| Image | Flash Photo | Damage, and the target's next attack misses |
| Audio | Bass Drop | Hits every enemy |
| Word doc | Track Changes | Heals the whole team 22% |
| PDF | Read-Only | Shields the whole team |
| Spreadsheet | #DIV/0! | Damage + burns for 3 rounds |
| Presentation | Keynote Speech | Whole team +6 ATK for the battle |
| Text file | Wall of Text | Big hit, bigger the more words it has |
| Program / installer | Execute | Big hit, double below 35% HP |
| Archive | Zip Bomb | Hits every enemy |
| Code | Infinite Loop | Damage, and the target loses its next turn |
| Data file | Corrupt Data | Damage, and heals itself |
| Anything else | by class: Overwrite / Defragment / Backstab | Huge hit / team heal / sure crit |

**Items.** Heal restores 40% to your most hurt fighter; Grenade does 22 damage to the user's target and can't miss. Equipment gives the whole team +3 ATK the moment you pick it up.

**Gold.** Every enemy you beat or recruit pays 35 x the battle's difficulty (about 14 gold at the start, 29 at the Recycle Bin), plus 40 for each boss.

**Folders.** Between battles you can open your real desktop folders. Every folder always has a Heal for sale, another item, a skill teacher and a file for hire; if its real files don't cover all of that, made-up residents fill in. Files living there don't fight; they:
- **teach** their special skill (30 gold; the fighter who learns it swaps out its old one),
- **sell** themselves as items - only files the classifier calls items (Heal 20, Grenade 25, Equipment 45),
- or **join your team for hire** (about 50-60 gold, based on their stats).

**Recruiting** is a move. Each fighter can try to recruit the enemy it's linked to. The button shows the odds; hover it to see the math:

```
recruit chance = damage dealt % x compatibility        (0% at full HP, max 95%)
compatibility  = 0.70
               + 0.30 if the two are the same class
               + 0.10 per personality trait they share (up to +0.40)
               - 0.15 for each time it already said no this battle
               x 0.50 if it's a boss          (the Recycle Bin: never)
```

Personality traits come from the NLG (`nlg.interpret_metadata`): size, kind of file, age, how recently it was edited, backup/temp, hidden/system. The more compatible a file is, the less you have to beat it down: at x1.20, half its HP gone already gives 60%; a stranger at x0.70 has to be down to about 15% HP for the same odds.

A **yes** takes the enemy out of the fight, and it joins your team afterwards with the HP it had left (at least half). A **no** uses that fighter's move, and the insulted enemy hits back right away with a guaranteed critical hit.

**Full team.** A 4th file (recruited or hired) means letting a teammate go (never your own file) or turning the newcomer away. The one who leaves usually (75%) leaves something behind: an item, or it teaches one of your fighters its special skill.

**AUTO** (A) plans ATTACK for everyone and plays each round out. It stops for decisions that are yours: good recruit odds (50%+, once per battle), low HP while you're carrying something that could help, loot, and team changes. Between battles it moves on by itself; click a folder button before it does to go shopping.

**Balance** (simulated over 300 runs per strategy, with at most 4 Heals to buy; numbers at the top of `combat/engine.py` and `game/roster.py`):

| How you play | Runs won |
|---|---|
| No healing items at all | ~5% |
| Heals, but no recruiting | ~29% |
| Heals + recruiting only at good odds (70%+) | ~72% |
| Heals + gambling on recruits at 45% | ~41% |

**Losing** just ends the run. Nothing on your real desktop is ever touched.

## Players and the database

The game opens on **WHO'S PLAYING?**: pick your profile, make a **NEW PLAYER**, or **PLAY AS GUEST**. **DELETE** next to a profile removes that player and all their runs, records and settings (it asks first).

| Role | Can do | Saved |
|---|---|---|
| Player (a profile) | Play, see their own **RECORDS**, keep their own settings, switch player | Everything, in the database |
| Guest | Play | Nothing |

Everything is in one SQLite file, `~/.desktop_warfare/desktop_warfare.db` (SQLite comes with Python; nothing to install).
Its 11 tables follow the ERD: `player`, `settings`, `run`, `file_scan`, `fighter`, `item`, `roster_member`,
`inventory_slot`, `battle`, `battle_event`, `recruitment_check`. Only file names and metadata are stored, never paths
or file contents. You can open the file in any SQLite viewer (e.g. DB Browser for SQLite) to look around.
If the file can't be opened, the game says so and everyone plays as Guest.

## Settings

The main menu's **SETTINGS** screen saves a player's choices with their profile in the database
(Guest play uses `~/.desktop_warfare_settings.json`):

| Setting | Choices | What it does |
|---|---|---|
| Fight on | Your desktop / A window | Desktop mode or the window version (desktop is Windows only) |
| Hide other windows | Yes / No | Minimize open windows during desktop fights so the icons show |
| AUTO battle at start | Off / On | Start each run with AUTO on |
| Battle speed | Normal / Fast / Faster | 1x / 1.5x / 2x animation speed |
| Speech bubbles | Lots / Some / Off | How often files talk on ordinary attacks and hits |

## Tests

No extra install needed:

```
python -m unittest discover -v
```

## Ground rules for keeping it compatible

- Classification rules live only in `classes_loot_equipment/classification.py`.
- Every line of dialogue lives only in `nlg/dialogue_library.py`.
- Fighter stats live only in `game/stats.py`, battle rules (damage, crits, dodges, mana, items, gold, prices, AUTO stops) only in `combat/engine.py`, and special skills only in `combat/skills.py`.
- The UI only draws the dicts it's handed (shape documented in `game/roster.py`). It never imports the scanner or the classifier.
- Nothing ever writes to, moves, or deletes a file on the player's desktop.
