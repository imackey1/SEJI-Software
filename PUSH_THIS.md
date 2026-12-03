# Ibrahim: your part of the final merge

1. On GitHub, open the **Code** tab. In the branch dropdown, type `final-core` and click **Create branch final-core from main**.
2. On that branch, click **Add file → Upload files** and drag in everything in this folder **except this file**:
   - folder `classes_loot_equipment`
   - folder `combat`
   - folder `desktop`
   - folder `game`
   - folder `storage`
   - folder `tests`
   - file `.gitignore`
   - file `README.md`
   - file `run_game.py`
3. Commit directly to `final-core`. Then open a pull request into `main` (don't merge it; Ibrahim merges all four together).

Files in this folder (25):

- `.gitignore`
- `README.md`
- `classes_loot_equipment/classification.py`
- `classes_loot_equipment/test_classification.py`
- `combat/__init__.py`
- `combat/engine.py`
- `combat/skills.py`
- `combat/tests/__init__.py`
- `combat/tests/test_engine.py`
- `desktop/__init__.py`
- `desktop/explorer.py`
- `desktop/fake.py`
- `desktop/overlay.py`
- `desktop/session.py`
- `desktop/tests/__init__.py`
- `desktop/tests/test_desktop.py`
- `game/__init__.py`
- `game/roster.py`
- `game/stats.py`
- `game/tests/test_roster.py`
- `run_game.py`
- `storage/__init__.py`
- `storage/database.py`
- `storage/recorder.py`
- `tests/test_storage.py`

The game only runs and passes its tests once all four parts are merged.
