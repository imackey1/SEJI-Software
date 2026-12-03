"""
Desktop Warfare - start the game.

    python run_game.py                     # scans your desktop and fights ON it (Windows)
    python run_game.py --window            # same game, in a normal window instead
    python run_game.py --folder "C:\\some\\folder"   # scans a folder instead (good for testing)
    python run_game.py --demo              # skip scanning, use the UI's demo characters
    python run_game.py --restore-icons     # put desktop icons back to how they were before the last fight

Fighting on the desktop is the default. If it isn't possible (not Windows,
or Explorer can't be reached), the game says why and opens the window.

The scan only reads metadata. Nothing on the desktop is changed.
Player profiles, settings and every run are saved in ~/.desktop_warfare/desktop_warfare.db (SQLite).
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path

from game import choose_lineup, make_dialogue_provider, plan_run, scan_and_build_roster


def main() -> None:
    parser = argparse.ArgumentParser(description="Desktop Warfare")
    parser.add_argument("--folder", action="append", type=Path,
                        help="scan this folder instead of the desktop (can repeat)")
    parser.add_argument("--demo", action="store_true",
                        help="skip scanning and use demo characters")
    parser.add_argument("--window", action="store_true",
                        help="play in a normal window instead of on the real desktop")
    parser.add_argument("--desktop", action="store_true",
                        help="(the default) fight on the real desktop: your icons move and battle there")
    parser.add_argument("--restore-icons", action="store_true",
                        help="put desktop icons back to the layout saved before the most recent fight, then exit")
    args = parser.parse_args()

    if args.restore_icons:
        from desktop import make_dpi_aware, restore_icons
        make_dpi_aware()
        print(restore_icons())
        return

    session = None
    if not args.window:
        from desktop import DesktopUnavailable, make_dpi_aware, open_session
        make_dpi_aware()  # before any window opens, so overlay and icons line up
        try:
            session = open_session()
            if not session.can_move:
                print("\"Auto arrange icons\" is on, so your icons can't move. "
                      "Fights will use copies of them. (Right-click the desktop > View to turn it off.)")
        except DesktopUnavailable as reason:
            print(f"Desktop mode isn't available ({reason}). Using the game window instead.")
    else:
        from desktop import recover_leftovers
        recover_leftovers()  # a crashed desktop-mode run may have left icons out

    try:
        _play(args, session)
    finally:
        if session is not None:
            session.close()  # every moved icon goes home


def _play(args, session) -> None:
    from storage import open_database
    from ui.main import run  # imported here so --help works without pygame

    dialogue = make_dialogue_provider()
    database = open_database()  # None if it can't be opened: everyone plays as Guest

    if args.demo:
        run(dialogue=dialogue, desktop=session, database=database)
        return

    roster = scan_and_build_roster(args.folder)
    print(f"Scan found {len(roster.fighters)} fighter(s) and {len(roster.items)} item(s).")

    if len(roster.fighters) < 2:
        print("Need at least 2 fighters to battle - using demo characters instead.")
        run(dialogue=dialogue, desktop=session, database=database)
        return

    rng = random.Random()

    def lineup():
        """A new random set of three of your files each time character select opens."""
        return [fighter.to_ui_dict() for fighter in choose_lineup(roster.fighters, rng=rng)]

    from scanner import icon_to_pygame_surface

    run(
        characters=lineup(),
        lineup=lineup,
        plan_run=lambda player: plan_run(roster, player, rng),
        dialogue=dialogue,
        icon_loader=icon_to_pygame_surface,
        desktop=session,
        database=database,
    )


if __name__ == "__main__":
    main()
