"""The user's settings, in settings.json."""
import json
import os

from cc4vi import paths

DEFAULTS = {"language": "en", "game_folder": "", "runner": "", "runner_folders": {}, "physique": {}}


def load():
    found = dict(DEFAULTS)
    if paths.SETTINGS.is_file():
        found |= json.loads(paths.SETTINGS.read_text("utf-8"))
    return found


def change(**changes):
    paths.DATA.mkdir(parents=True, exist_ok=True)
    fresh = paths.SETTINGS.with_suffix(".new")
    fresh.write_text(json.dumps(load() | changes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(fresh, paths.SETTINGS)  # never a half-written file
