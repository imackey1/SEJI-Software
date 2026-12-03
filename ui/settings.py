"""
settings.py
-----------
The player's choices from the SETTINGS screen. A logged-in player's choices
are saved in the database with their profile (storage/database.py); Guest
play keeps them in a small file in the home folder (~/.desktop_warfare_settings.json).

Nothing here is required: a missing or broken file just means the defaults.
"""

from __future__ import annotations

import json
from pathlib import Path

SETTINGS_FILE = Path.home() / ".desktop_warfare_settings.json"

# Every option: its choices in the order the button cycles through them,
# with the label shown for each. The first choice is the default.
OPTIONS = {
    "play_on": [("desktop", "Your desktop"), ("window", "A window")],
    "hide_windows": [(True, "Yes"), (False, "No")],
    "auto": [(False, "Off"), (True, "On")],
    "speed": [("normal", "Normal"), ("fast", "Fast"), ("faster", "Faster")],
    "speech": [("lots", "Lots"), ("some", "Some"), ("off", "Off")],
}

# What each option is called on the screen, and one line explaining it.
LABELS = {
    "play_on": ("Fight on", "Your real desktop icons fight (Windows), or play in this window."),
    "hide_windows": ("Hide other windows", "Minimize open windows during desktop fights so the icons show."),
    "auto": ("AUTO battle at start", "Start every run with AUTO on. You can still toggle it with A."),
    "speed": ("Battle speed", "How fast attacks and animations play."),
    "speech": ("Speech bubbles", "How often files talk during ordinary attacks and hits."),
}

SPEED_FACTOR = {"normal": 1.0, "fast": 1.5, "faster": 2.0}

DEFAULTS = {key: choices[0][0] for key, choices in OPTIONS.items()}


def clean(saved) -> dict:
    """Any saved settings (from the file or a player's database row), with defaults for anything missing or invalid."""
    settings = dict(DEFAULTS)
    if isinstance(saved, dict):
        for key, choices in OPTIONS.items():
            if key in saved and saved[key] in [value for value, _ in choices]:
                settings[key] = saved[key]
    return settings


def load(path: Path = SETTINGS_FILE) -> dict:
    """The saved settings, with defaults filled in for anything missing or invalid."""
    try:
        saved = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dict(DEFAULTS)
    return clean(saved)


def save(settings: dict, path: Path = SETTINGS_FILE) -> bool:
    """Write the settings; True if it worked (a read-only home folder just means they aren't kept)."""
    try:
        Path(path).write_text(json.dumps({k: settings[k] for k in OPTIONS}, indent=2), encoding="utf-8")
        return True
    except OSError:
        return False


def cycle(settings: dict, key: str) -> None:
    """Move an option to its next choice (wrapping around)."""
    values = [value for value, _ in OPTIONS[key]]
    settings[key] = values[(values.index(settings[key]) + 1) % len(values)]


def label(settings: dict, key: str) -> str:
    return dict(OPTIONS[key])[settings[key]]
