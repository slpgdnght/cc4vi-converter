"""What the program needs to know about a GTA VI runner. One adapter per runner, each in its own file of this folder.

To add a runner, add a file with a class derived from `Adapter` and `ADAPTER = ThatClass()`. Nothing else changes.
"""
import fnmatch
import json
import os
import pathlib
import subprocess
from typing import NamedTuple

LOCAL = pathlib.Path(os.environ.get("LOCALAPPDATA") or "~").expanduser()
ROAMING = pathlib.Path(os.environ.get("APPDATA") or "~").expanduser()
# Programs that come with a runner but do not run the game (list of VISE's own manager).
HELPERS = ("*setup*", "*install*", "unins*", "*crash*", "*updat*", "*launcher*", "*helper*", "tequila-native*",
           "tequila-mods*", "larp-convert*", "larp-baker*", "game_*", "gta6*", "darner-native*")


class Runner(NamedTuple):
    """A runner on this computer: its adapter and its folder."""
    adapter: "Adapter"
    folder: pathlib.Path

    @property
    def programs(self):
        return self.adapter.programs(self.folder)

    @property
    def home(self):
        """Where VISE lives: the folder with `packages`, `plugins` and `vise.log`."""
        return self.adapter.home(self.folder)

    @property
    def packages(self):
        return self.home / "packages"

    def saves(self):
        """Every folder with saved games of this runner."""
        found = {p.resolve(): None for data in self.adapter.data(self.folder) for p in sorted(data.glob("*/saves"))}
        return list(found)

    def running(self):
        names = {p.name.lower() for p in self.programs}
        return any(line.split('","')[0].strip('"').lower() in names for line in processes())


class Adapter:
    id = ""
    name = ""
    patterns = ()     # names of the program that runs the game
    others = ()       # names that look like it but belong to another runner
    verified = False  # True only once converted clothes have been seen working in game with it

    def programs(self, folder):
        try:
            names = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".exe")
        except OSError:
            return []
        return [p for p in names if any(fnmatch.fnmatch(p.name.lower(), x) for x in self.patterns)
                and not any(fnmatch.fnmatch(p.name.lower(), x) for x in (*HELPERS, *self.others))]

    def places(self, game):
        """Folders where it may be installed. `game`: the game folder, or None."""
        return []

    def home(self, folder):
        return folder

    def data(self, folder):
        """Folders that hold one folder per player, with its saves."""
        return [folder / "data"]

    def notes(self, folder):
        """Keys of the warnings the user should read about this installation."""
        return []

    def find(self, game=None):
        """Its folders on this computer."""
        found = {}
        for place in self.places(game):
            if place.is_dir() and self.programs(place):
                found[place.resolve()] = None
        return list(found)


def launcher_config(name):
    """`launcher-config.json` of the launchers that descend from VODKA's."""
    try:
        found = json.loads((ROAMING / name / "launcher-config.json").read_text("utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def config_path(config, key):
    value = (config.get("paths") or {}).get(key)
    return pathlib.Path(value) if isinstance(value, str) and value else None


def processes():
    done = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True, errors="replace",
                          creationflags=subprocess.CREATE_NO_WINDOW)
    if done.returncode:
        raise OSError(done.stderr.strip() or "tasklist")
    return done.stdout.splitlines()
