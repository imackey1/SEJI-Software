"""
Desktop Warfare - who's playing, main menu, records, settings and character select.

The UI doesn't scan or classify anything itself. Whoever calls run()
hands it fighter dicts (see game/roster.py for the shape), and it draws
them. Run on its own, it uses the demo characters below so the screens
can be worked on without a real desktop scan.

From the project root:
    python run_game.py      # real game: scans your desktop
    python -m ui.main       # UI only, demo characters
"""

from datetime import datetime

import pygame

from . import settings as settings_store
from .battle_screen import BattleScreen, fit_text
from .icons import IconCache

# Window settings
WIDTH = 900
HEIGHT = 700

# Colors
BG_COLOR = (20, 24, 35)
BUTTON_COLOR = (45, 55, 75)
HOVER_COLOR = (70, 90, 125)
SELECTED_COLOR = (60, 100, 150)
TEXT_COLOR = (255, 255, 255)
SECONDARY_TEXT = (180, 190, 205)
DISABLED_COLOR = (34, 40, 54)
GOLD_COLOR = (240, 200, 80)
WON_COLOR = (110, 220, 130)
LOST_COLOR = (235, 110, 110)

# Demo character data, used only when no real scan is passed in.
# Class names match classes_loot_equipment: Barbarian / Mage / Rogue.
DEMO_CHARACTERS = [
    {
        "name": "quarterly_report.docx",
        "class": "Mage",
        "hp": 54,
        "atk": 20,
        "speed": 35,
        "description": "A careful and strategic fighter."
    },
    {
        "name": "vacation_clip.mp4",
        "class": "Barbarian",
        "hp": 85,
        "atk": 14,
        "speed": 20,
        "description": "A powerful fighter with high health."
    },
    {
        "name": "sketchy_installer.exe",
        "class": "Rogue",
        "hp": 61,
        "atk": 12,
        "speed": 70,
        "description": "A fast and unpredictable fighter."
    }
]

DEMO_ENEMY = {
    "name": "enemy_file.exe",
    "class": "Rogue",
    "hp": 80,
    "atk": 12,
    "speed": 40,
    "description": "A fast and unpredictable fighter."
}

# A demo run (4 battles: a boss, then the Recycle Bin; loot; a folder), used only when no real scan is passed in.
DEMO_RUN = {
    "enemies": [
        {"name": "old_notes.txt", "class": "Mage", "hp": 40, "atk": 13, "speed": 45, "difficulty": 0.6},
        {"name": "enemy_file.exe", "class": "Rogue", "hp": 50, "atk": 10, "speed": 65, "difficulty": 0.8},
        {"name": "giant_backup.zip", "class": "Barbarian", "hp": 110, "atk": 17, "speed": 30, "boss": True,
         "difficulty": 0.9},
        {"name": "Recycle Bin", "class": "Barbarian", "hp": 160, "atk": 14, "speed": 40, "boss": True,
         "final": True, "skill": "empty_bin", "difficulty": 1.0},
    ],
    "reserve": [
        {"name": "holiday.mp4", "class": "Barbarian", "hp": 100, "atk": 16, "speed": 30},
        {"name": "budget.xlsx", "class": "Mage", "hp": 65, "atk": 20, "speed": 45},
    ],
    "folders": [
        {"name": "Projects", "residents": [
            {"kind": "teacher", "data": {"name": "pitch_deck.pptx", "class": "Mage", "hp": 60, "atk": 18, "speed": 40}},
            {"kind": "shop", "data": {"name": "deploy.ps1", "role": "Grenade"}},
            {"kind": "hire", "data": {"name": "mockup.png", "class": "Rogue", "hp": 60, "atk": 12, "speed": 65}},
        ]},
    ],
    "loot": [
        {"name": "thesis_backup.docx", "role": "Heal", "description": "Restores 40% of max HP"},
        {"name": "cleanup.bat", "role": "Grenade", "description": "Deals 22 damage - can't miss"},
        {"name": "settings.ini", "role": "Equipment", "description": "+3 ATK for the rest of the run"},
    ],
}

# Main menu buttons
start_button = pygame.Rect(300, 250, 300, 58)
records_button = pygame.Rect(300, 320, 300, 58)
settings_button = pygame.Rect(300, 390, 300, 58)
switch_button = pygame.Rect(300, 460, 300, 58)
exit_button = pygame.Rect(300, 530, 300, 58)

# WHO'S PLAYING? screen: one button per saved profile, then New player / Guest
PROFILE_ROWS = 6
PROFILE_BUTTONS = [pygame.Rect(150, 150 + i * 62, 490, 52) for i in range(PROFILE_ROWS)]
DELETE_BUTTONS = [pygame.Rect(650, 150 + i * 62, 100, 52) for i in range(PROFILE_ROWS)]
DELETE_COLOR = (92, 42, 50)
DELETE_HOVER = (150, 58, 70)
delete_panel = pygame.Rect(170, 220, 560, 260)
confirm_delete_button = pygame.Rect(215, 395, 220, 55)
keep_button = pygame.Rect(465, 395, 220, 55)
new_player_button = pygame.Rect(150, 560, 295, 55)
guest_button = pygame.Rect(455, 560, 295, 55)
name_box = pygame.Rect(150, 560, 600, 55)

# RECORDS screen columns: (heading, x)
RECORD_COLUMNS = [("Date", 60), ("Started as", 200), ("Result", 445), ("Battles", 540), ("Gold", 645),
                  ("Recruits", 730)]
RECORD_ROWS = 8
RESULT_LABELS = {"won": ("WON", WON_COLOR), "lost": ("Lost", LOST_COLOR), "quit": ("Quit", SECONDARY_TEXT),
                 "in_progress": ("Playing", SECONDARY_TEXT)}

# Character card slots (up to three cards)
CARD_SLOTS = [
    pygame.Rect(70, 200, 240, 110),
    pygame.Rect(330, 200, 240, 110),
    pygame.Rect(590, 200, 240, 110)
]

CARD_ICON_SIZE = 64
DETAIL_ICON_SIZE = 120

back_button = pygame.Rect(70, 600, 180, 55)

# Settings screen: one row per option, its current choice on a button you click to change
SETTINGS_ROWS = list(settings_store.OPTIONS)
SETTING_BUTTONS = {key: pygame.Rect(560, 150 + i * 82, 270, 54) for i, key in enumerate(SETTINGS_ROWS)}
confirm_button = pygame.Rect(650, 600, 180, 55)


def run(characters=None, pick_enemy=None, dialogue=None, plan_run=None, icon_loader=None, desktop=None,
        settings_file=None, database=None, lineup=None):
    """
    Open the game window and run until the player quits.

    characters:  up to 3 fighter dicts to offer on the character-select screen.
    lineup:      function() -> up to 3 fighter dicts. If given, it's called every time character select
                 opens, so each run offers a fresh random lineup (characters is then ignored).
    plan_run:    function(player_dict) -> {"enemies", "loot", "reserve", "folders"} for a run (game.plan_run).
    pick_enemy:  older single-battle option, used only if plan_run isn't given.
    dialogue:    function(situation, fighter_dict) -> str, for battle lines.
    icon_loader: function(icon_path, size) -> Surface, to draw real file icons.
    desktop:     a desktop.DesktopSession to fight on the real desktop, or None for the window.
    settings_file: where Guest play saves the SETTINGS screen's choices (default: ~/.desktop_warfare_settings.json).
    database:    a storage.Database. With one, the game opens on WHO'S PLAYING? and saves every run and each
                 player's settings; without one, everyone plays as Guest and nothing is recorded.
    """
    characters = list(characters or DEMO_CHARACTERS)[:len(CARD_SLOTS)]
    if plan_run is None:
        if pick_enemy is not None:
            plan_run = lambda player: {"enemies": [pick_enemy(player)], "loot": []}
        else:
            plan_run = lambda player: {"enemies": [dict(e) for e in DEMO_RUN["enemies"]],
                                       "loot": [dict(i) for i in DEMO_RUN["loot"]],
                                       "reserve": [dict(e) for e in DEMO_RUN["reserve"]],
                                       "folders": DEMO_RUN["folders"]}
    settings_file = settings_file or settings_store.SETTINGS_FILE
    account = {"player": None}   # the logged-in profile (a database row), or None for Guest
    login = {"typing": None, "error": "", "profiles": [], "confirm": None}  # confirm: a profile about to be deleted

    def db_call(method, *args, default=None):
        """Ask the database something; if it fails, say so once and carry on as Guest."""
        nonlocal database
        if database is None:
            return default
        try:
            return getattr(database, method)(*args)
        except Exception as error:
            print(f"The save file stopped working ({error}). Playing on without saving.")
            database = None
            account["player"] = None
            return default

    def load_prefs():
        if account["player"] is not None:
            saved = db_call("load_settings", account["player"]["player_id"])
            if saved is not None:
                return settings_store.clean(saved)
            prefs = settings_store.load(settings_file)   # a new profile starts from this PC's choices
            db_call("save_settings", account["player"]["player_id"], prefs)
            return prefs
        return settings_store.load(settings_file)

    def save_prefs():
        if account["player"] is not None:
            db_call("save_settings", account["player"]["player_id"], prefs)
        else:
            settings_store.save(prefs, settings_file)

    def log_in(player_id):
        nonlocal prefs, auto_mode
        account["player"] = db_call("log_in", player_id)
        prefs = load_prefs()
        auto_mode = prefs["auto"]

    def play_as_guest():
        nonlocal prefs, auto_mode
        account["player"] = None
        prefs = settings_store.load(settings_file)
        auto_mode = prefs["auto"]

    def show_profiles():
        login.update(typing=None, error="", confirm=None, profiles=db_call("players", default=[])[:PROFILE_ROWS])
        return "profiles"

    def delete_profile(profile):
        """Delete a player and everything saved for them (runs, records, settings)."""
        db_call("delete_player", profile["player_id"])
        if account["player"] is not None and account["player"]["player_id"] == profile["player_id"]:
            play_as_guest()   # you can't stay logged in as a player who no longer exists
        return show_profiles()

    def new_recorder():
        if account["player"] is None or database is None:
            return None
        from storage import RunRecorder
        return RunRecorder(database, account["player"]["player_id"])

    prefs = settings_store.load(settings_file)
    auto_mode = prefs["auto"]  # then remembered between runs
    character_buttons = CARD_SLOTS[:len(characters)]

    def deal():
        """A fresh set of files for character select (when the game was given a lineup function)."""
        nonlocal characters, character_buttons, selected_character
        if lineup is not None:
            dealt = list(lineup() or [])[:len(CARD_SLOTS)]
            if dealt:
                characters = dealt
                character_buttons = CARD_SLOTS[:len(characters)]
        selected_character = 0
        return "character_select"
    icons = IconCache(icon_loader)

    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Desktop Warfare")

    # Fonts
    title_font = pygame.font.SysFont("arial", 54, bold=True)
    heading_font = pygame.font.SysFont("arial", 32, bold=True)
    button_font = pygame.font.SysFont("arial", 25)
    small_font = pygame.font.SysFont("arial", 20)
    file_font = pygame.font.SysFont("arial", 15)

    # Screen navigation
    current_screen = show_profiles() if database is not None else "menu"
    selected_character = 0
    battle = None
    fight = {"on_desktop": False, "hidden": []}  # this battle's mode, and windows tidied away for it

    clock = pygame.time.Clock()
    frame_ms = 16
    running = True

    def leave_battle(battle, screen):
        """Save how the run ended, put desktop icons (and any windows we minimized) back, return to the window."""
        battle.end_record()
        if fight["on_desktop"]:
            from desktop import overlay
            battle.close()
            screen = overlay.leave()
            overlay.restore_view(fight["hidden"])
            fight.update(on_desktop=False, hidden=[])
        return screen

    def setting_available(key):
        """Desktop-only options are greyed out when desktop mode can't run on this PC."""
        return desktop is not None or key not in ("play_on", "hide_windows")

    def draw_settings(mouse_pos):
        draw_centered_text("SETTINGS", heading_font, TEXT_COLOR, (WIDTH // 2, 80))
        for key in SETTINGS_ROWS:
            rect = SETTING_BUTTONS[key]
            name, help_text = settings_store.LABELS[key]
            available = setting_available(key)
            color = TEXT_COLOR if available else SECONDARY_TEXT
            title = button_font.render(name, True, color)
            screen.blit(title, (90, rect.y + 2))
            if not available:
                help_text = "Desktop mode needs Windows - this PC plays in the window."
            hint = file_font.render(fit_text(help_text, file_font, 450), True, SECONDARY_TEXT)
            screen.blit(hint, (90, rect.y + 34))
            if available:
                draw_button(rect, settings_store.label(prefs, key), mouse_pos)
            else:
                pygame.draw.rect(screen, (34, 40, 54), rect, border_radius=10)
                draw_centered_text("Windows only", button_font, SECONDARY_TEXT, rect.center)
        draw_centered_text("Changes are saved automatically.", file_font, SECONDARY_TEXT, (WIDTH // 2, 575))
        draw_button(back_button, "BACK", mouse_pos)

    def draw_centered_text(text, font, color, center, max_width=None):
        if max_width is not None:
            text = fit_text(text, font, max_width)
        rendered = font.render(text, True, color)
        rect = rendered.get_rect(center=center)
        screen.blit(rendered, rect)

    def draw_button(rect, label, mouse_pos, selected=False, enabled=True):
        if not enabled:
            pygame.draw.rect(screen, DISABLED_COLOR, rect, border_radius=10)
            draw_centered_text(label, button_font, SECONDARY_TEXT, rect.center)
            return
        if selected:
            color = SELECTED_COLOR
        elif rect.collidepoint(mouse_pos):
            color = HOVER_COLOR
        else:
            color = BUTTON_COLOR

        pygame.draw.rect(
            screen, color, rect, border_radius=10
        )

        draw_centered_text(
            label, button_font, TEXT_COLOR, rect.center
        )

    def draw_main_menu(mouse_pos):
        draw_centered_text(
            "DESKTOP WARFARE",
            title_font,
            TEXT_COLOR,
            (WIDTH // 2, 150)
        )

        player = account["player"]
        who = f"Playing as {player['name']}" if player else "Playing as Guest - nothing is saved"
        draw_centered_text(who, small_font, SECONDARY_TEXT, (WIDTH // 2, 205))
        draw_button(start_button, "START GAME", mouse_pos)
        draw_button(records_button, "RECORDS", mouse_pos, enabled=player is not None)
        draw_button(settings_button, "SETTINGS", mouse_pos)
        draw_button(switch_button, "SWITCH PLAYER", mouse_pos, enabled=database is not None)
        draw_button(exit_button, "EXIT", mouse_pos)

    def draw_profiles(mouse_pos):
        draw_centered_text("WHO'S PLAYING?", heading_font, TEXT_COLOR, (WIDTH // 2, 75))
        draw_centered_text("Pick your profile. Your runs, records and settings are saved to it.",
                           file_font, SECONDARY_TEXT, (WIDTH // 2, 115))
        if not login["profiles"]:
            draw_centered_text("No players yet. Make one to start saving your runs.",
                               small_font, SECONDARY_TEXT, (WIDTH // 2, 250))
        idle = login["typing"] is None and login["confirm"] is None   # nothing else on screen wants the mouse
        for profile, rect, delete_rect in zip(login["profiles"], PROFILE_BUTTONS, DELETE_BUTTONS):
            if login["typing"] is None:
                hover = idle and delete_rect.collidepoint(mouse_pos)
                pygame.draw.rect(screen, DELETE_HOVER if hover else DELETE_COLOR, delete_rect, border_radius=10)
                draw_centered_text("DELETE", file_font, TEXT_COLOR, delete_rect.center)
            color = HOVER_COLOR if rect.collidepoint(mouse_pos) and idle else BUTTON_COLOR
            pygame.draw.rect(screen, color, rect, border_radius=10)
            name = button_font.render(fit_text(profile["name"], button_font, 260), True, TEXT_COLOR)
            screen.blit(name, name.get_rect(midleft=(rect.x + 20, rect.centery)))
            runs = f"{profile['runs']} run{'s' if profile['runs'] != 1 else ''} - {profile['wins']} won"
            info = file_font.render(runs, True, SECONDARY_TEXT)
            screen.blit(info, info.get_rect(midright=(rect.right - 20, rect.centery)))
        if login["error"]:
            draw_centered_text(login["error"], small_font, LOST_COLOR, (WIDTH // 2, 535))
        if login["typing"] is None:
            draw_button(new_player_button, "NEW PLAYER", mouse_pos)
            draw_button(guest_button, "PLAY AS GUEST", mouse_pos)
            draw_centered_text("Guests can play, but nothing is saved.", file_font, SECONDARY_TEXT,
                               (WIDTH // 2, 640))
        else:
            pygame.draw.rect(screen, BUTTON_COLOR, name_box, border_radius=10)
            pygame.draw.rect(screen, SELECTED_COLOR, name_box, width=2, border_radius=10)
            typed = button_font.render(login["typing"] + "|", True, TEXT_COLOR)
            screen.blit(typed, typed.get_rect(midleft=(name_box.x + 20, name_box.centery)))
            draw_centered_text("Type a name and press Enter. Esc cancels.", file_font, SECONDARY_TEXT,
                               (WIDTH // 2, 640))
        if login["confirm"] is not None:
            doomed = login["confirm"]
            pygame.draw.rect(screen, BG_COLOR, delete_panel.inflate(16, 16), border_radius=16)
            pygame.draw.rect(screen, (34, 40, 54), delete_panel, border_radius=14)
            pygame.draw.rect(screen, DELETE_HOVER, delete_panel, width=2, border_radius=14)
            draw_centered_text(f"Delete {doomed['name']}?", heading_font, TEXT_COLOR, (WIDTH // 2, 265),
                               max_width=delete_panel.width - 40)
            runs = f"{doomed['runs']} run{'s' if doomed['runs'] != 1 else ''}"
            draw_centered_text(f"Their {runs}, records and settings are deleted too.", small_font,
                               SECONDARY_TEXT, (WIDTH // 2, 315))
            draw_centered_text("This can't be undone.", small_font, LOST_COLOR, (WIDTH // 2, 348))
            hover = confirm_delete_button.collidepoint(mouse_pos)
            pygame.draw.rect(screen, DELETE_HOVER if hover else DELETE_COLOR, confirm_delete_button, border_radius=10)
            draw_centered_text("DELETE", button_font, TEXT_COLOR, confirm_delete_button.center)
            draw_button(keep_button, "KEEP", mouse_pos)

    def draw_records(mouse_pos):
        player = account["player"]
        draw_centered_text(f"{player['name'].upper()}'S RECORDS", heading_font, TEXT_COLOR, (WIDTH // 2, 60),
                           max_width=WIDTH - 80)
        stats = db_call("stats", player["player_id"], default=None) or {}
        history = db_call("history", player["player_id"], RECORD_ROWS, default=[])
        if stats:
            best = f"{stats['best_battles']}/9 battles"
            draw_centered_text(f"Runs {stats['runs']}    Won {stats['wins']}    Best {best}    "
                               f"Most gold {stats['best_gold']}", small_font, TEXT_COLOR, (WIDTH // 2, 108))
            favorite = f"    Favorite class: {stats['favorite_class']}" if stats["favorite_class"] else ""
            draw_centered_text(f"Recruited {stats['recruits']} of {stats['recruit_tries']} files asked{favorite}",
                               small_font, SECONDARY_TEXT, (WIDTH // 2, 138))
        for heading, x in RECORD_COLUMNS:
            label = file_font.render(heading.upper(), True, SECONDARY_TEXT)
            screen.blit(label, (x, 180))
        pygame.draw.line(screen, BUTTON_COLOR, (50, 204), (WIDTH - 50, 204), 2)
        if not history:
            draw_centered_text("No runs yet. Press START GAME on the menu to play your first.",
                               small_font, SECONDARY_TEXT, (WIDTH // 2, 300))
        for i, row in enumerate(history):
            y = 216 + i * 40
            if i % 2 == 0:
                pygame.draw.rect(screen, (28, 34, 48), pygame.Rect(50, y - 4, WIDTH - 100, 36), border_radius=6)
            try:
                when = datetime.fromisoformat(row["started_at"]).strftime("%b %d %H:%M")
            except ValueError:
                when = row["started_at"][:16]
            result, color = RESULT_LABELS.get(row["status"], (row["status"], SECONDARY_TEXT))
            cells = [(when, SECONDARY_TEXT), (fit_text(row["starting_file"], small_font, 225), TEXT_COLOR),
                     (result, color), (f"{row['battles_won']}/9", TEXT_COLOR), (str(row["gold"]), GOLD_COLOR),
                     (str(row["recruits"]), TEXT_COLOR)]
            for (text, color), (_, x) in zip(cells, RECORD_COLUMNS):
                screen.blit(small_font.render(text, True, color), (x, y + 2))
        counts = db_call("counts", default=None)
        if counts:
            draw_centered_text(f"Saved in the game's database: {counts['run']} runs, {counts['battle']} battles, "
                               f"{counts['battle_event']} battle events, {counts['recruitment_check']} recruit rolls "
                               f"(all players)", file_font, SECONDARY_TEXT, (WIDTH // 2, 562), max_width=WIDTH - 80)
        draw_button(back_button, "BACK", mouse_pos)

    def draw_character_selection(mouse_pos):
        draw_centered_text(
            "CHOOSE YOUR FILE",
            heading_font,
            TEXT_COLOR,
            (WIDTH // 2, 90)
        )

        # Character cards
        for i, character in enumerate(characters):
            rect = character_buttons[i]
            selected = (i == selected_character)

            color = SELECTED_COLOR if selected else BUTTON_COLOR

            if rect.collidepoint(mouse_pos) and not selected:
                color = HOVER_COLOR

            pygame.draw.rect(
                screen, color, rect, border_radius=10
            )

            # The file's own icon on the left, class and name beside it
            icon = icons.get(character, CARD_ICON_SIZE)
            screen.blit(icon, icon.get_rect(center=(rect.x + 48, rect.centery)))
            text_x = rect.x + 92 + (rect.width - 100) // 2

            draw_centered_text(
                character["class"],
                button_font,
                TEXT_COLOR,
                (text_x, rect.y + 38)
            )

            draw_centered_text(
                character["name"],
                file_font,
                SECONDARY_TEXT,
                (text_x, rect.y + 75),
                max_width=rect.width - 110
            )

        # Selected character details
        character = characters[selected_character]

        pygame.draw.rect(
            screen,
            BUTTON_COLOR,
            pygame.Rect(180, 365, 540, 190),
            border_radius=12
        )

        # Big icon on the left of the details panel; text centered in the rest
        big_icon = icons.get(character, DETAIL_ICON_SIZE)
        screen.blit(big_icon, big_icon.get_rect(center=(260, 460)))
        DETAIL_X = 475

        draw_centered_text(
            character["name"],
            button_font,
            TEXT_COLOR,
            (DETAIL_X, 405),
            max_width=400
        )

        draw_centered_text(
            "Class: " + character["class"],
            small_font,
            SECONDARY_TEXT,
            (DETAIL_X, 445)
        )

        draw_centered_text(
            "HP: " + str(character["hp"]) +
            "    ATK: " + str(character.get("atk", "-")) +
            "    Speed: " + str(character["speed"]),
            small_font,
            TEXT_COLOR,
            (DETAIL_X, 480)
        )

        draw_centered_text(
            character["description"],
            small_font,
            SECONDARY_TEXT,
            (DETAIL_X, 520),
            max_width=400
        )

        draw_button(back_button, "BACK", mouse_pos)
        draw_button(confirm_button, "CONFIRM", mouse_pos)

    # Main game loop. The try/finally makes sure desktop icons always go back
    # home, even if the window is closed mid-fight or something crashes.
    try:
        while running:
            mouse_pos = pygame.mouse.get_pos()

            for event in pygame.event.get():

                if event.type == pygame.QUIT:
                    running = False

                elif current_screen == "profiles":
                    if login["confirm"] is not None:   # "Delete <name>?" is open: only its buttons work
                        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                            if confirm_delete_button.collidepoint(event.pos):
                                current_screen = delete_profile(login["confirm"])
                            elif keep_button.collidepoint(event.pos):
                                login["confirm"] = None
                        elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                            login["confirm"] = None
                    elif login["typing"] is not None and event.type == pygame.KEYDOWN:
                        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                            try:
                                player_id = database.create_player(login["typing"])
                            except ValueError as problem:
                                login["error"] = str(problem)
                            except Exception:
                                db_call("players")   # reports the broken save file and drops it
                                current_screen = "menu"
                            else:
                                log_in(player_id)
                                current_screen = "menu"
                        elif event.key == pygame.K_ESCAPE:
                            login.update(typing=None, error="")
                        elif event.key == pygame.K_BACKSPACE:
                            login["typing"] = login["typing"][:-1]
                        elif getattr(event, "unicode", "") and event.unicode.isprintable() \
                                and len(login["typing"]) < 16:
                            login["typing"] += event.unicode
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and login["typing"] is None:
                        for profile, rect, delete_rect in zip(login["profiles"], PROFILE_BUTTONS, DELETE_BUTTONS):
                            if delete_rect.collidepoint(event.pos):
                                login.update(confirm=profile, error="")
                            elif rect.collidepoint(event.pos):
                                log_in(profile["player_id"])
                                current_screen = "menu"
                        if new_player_button.collidepoint(event.pos):
                            login.update(typing="", error="")
                        elif guest_button.collidepoint(event.pos):
                            play_as_guest()
                            current_screen = "menu"

                elif current_screen == "records":
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        if back_button.collidepoint(event.pos):
                            current_screen = "menu"

                elif current_screen == "menu":
                    if event.type == pygame.MOUSEBUTTONDOWN:
                        if event.button == 1:

                            if start_button.collidepoint(event.pos):
                                current_screen = deal()

                            elif records_button.collidepoint(event.pos) and account["player"] is not None:
                                current_screen = "records"

                            elif settings_button.collidepoint(event.pos):
                                current_screen = "settings"

                            elif switch_button.collidepoint(event.pos) and database is not None:
                                current_screen = show_profiles()

                            elif exit_button.collidepoint(event.pos):
                                running = False

                elif current_screen == "settings":
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        if back_button.collidepoint(event.pos):
                            current_screen = "menu"
                        for key, rect in SETTING_BUTTONS.items():
                            if rect.collidepoint(event.pos) and setting_available(key):
                                settings_store.cycle(prefs, key)
                                if key == "auto":
                                    auto_mode = prefs["auto"]
                                save_prefs()

                elif current_screen == "character_select":
                    if event.type == pygame.MOUSEBUTTONDOWN:
                        if event.button == 1:

                            for i, rect in enumerate(character_buttons):
                                if rect.collidepoint(event.pos):
                                    selected_character = i

                            if back_button.collidepoint(event.pos):
                                current_screen = "menu"

                            elif confirm_button.collidepoint(event.pos):
                                # Create battle using selected character
                                player = characters[selected_character]
                                settings = dict(plan=plan_run(player), dialogue=dialogue,
                                                icon_loader=icon_loader, auto=auto_mode, speech=prefs["speech"],
                                                recorder=new_recorder())
                                if desktop is not None and prefs["play_on"] == "desktop":
                                    # Fight on the real desktop: full-screen see-through overlay.
                                    # The icons live on the desktop, under every open window, so
                                    # those get minimized for the fight (Settings can turn that off).
                                    from desktop import overlay
                                    from .desktop_battle import DesktopBattleScreen
                                    hidden = overlay.clear_view() if prefs["hide_windows"] else []
                                    screen = overlay.enter()
                                    fight.update(on_desktop=True, hidden=hidden)
                                    battle = DesktopBattleScreen(player, desktop, screen.get_size(), **settings)
                                else:
                                    battle = BattleScreen(player, **settings)

                                current_screen = "battle"

                elif current_screen == "battle":
                    # Pass mouse and keyboard events to the battle screen
                    result = battle.handle_event(event)
                    auto_mode = battle.auto
                    if result:
                        screen = leave_battle(battle, screen)
                        battle = None
                        current_screen = "menu" if result == "menu" else deal()

            # Draw current screen
            screen.fill(BG_COLOR)

            if current_screen == "menu":
                draw_main_menu(mouse_pos)

            elif current_screen == "profiles":
                draw_profiles(mouse_pos)

            elif current_screen == "records":
                draw_records(mouse_pos)

            elif current_screen == "character_select":
                draw_character_selection(mouse_pos)

            elif current_screen == "settings":
                draw_settings(mouse_pos)

            elif current_screen == "battle":
                battle.update(frame_ms * settings_store.SPEED_FACTOR[prefs["speed"]])
                battle.draw(screen)

            pygame.display.flip()
            frame_ms = min(50, clock.tick(60))  # cap so a stutter can't skip an animation
    finally:
        if battle is not None:
            battle.end_record()  # closing the window mid-run counts as quitting it
        if fight["on_desktop"] and battle is not None:
            battle.close()
            from desktop import overlay
            overlay.restore_view(fight["hidden"])

    pygame.quit()


if __name__ == "__main__":
    run()
