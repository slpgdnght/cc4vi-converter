"""The GTA VI runners the program knows, and the one the user has chosen."""
import importlib
import pathlib
import pkgutil

from cc4vi import paths, settings
from cc4vi.localization import Problem
from cc4vi.runners.base import Adapter, Runner  # noqa: F401

_found = [importlib.import_module(f"{__name__}.{m.name}").ADAPTER for m in pkgutil.iter_modules(__path__)
          if m.name != "base"]
ADAPTERS = {a.id: a for a in sorted(_found, key=lambda a: (not a.verified, a.id == "other", a.name.lower()))}


def game_folder(config=None):
    chosen = (config or settings.load())["game_folder"]
    return pathlib.Path(chosen) if chosen else None


def detect():
    """Every runner found on this computer, verified ones first."""
    game = game_folder()
    return [Runner(adapter, folder) for adapter in ADAPTERS.values() for folder in adapter.find(game)]


def at(ident, folder):
    """The runner of that kind in a folder, or a Problem that says why it is not one."""
    adapter, folder = ADAPTERS[ident], pathlib.Path(folder)
    if not adapter.programs(folder):
        raise Problem("error.no_runner_at", runner=adapter.name, folder=str(folder))
    return Runner(adapter, folder)


def current(config=None):
    """The chosen runner. Without a choice, the first one detected. None if there is none."""
    config = config or settings.load()
    ident = config["runner"]
    if ident not in ADAPTERS:
        return next(iter(detect()), None)
    folder = config["runner_folders"].get(ident)
    folders = [pathlib.Path(folder)] if folder else ADAPTERS[ident].find(game_folder(config))
    return Runner(ADAPTERS[ident], folders[0]) if folders else None


def needed():
    runner = current()
    if not runner:
        raise Problem("error.no_runner")
    if not runner.programs:
        raise Problem("error.no_runner_at", runner=runner.adapter.name, folder=str(runner.folder))
    return runner


def choose(ident, folder=None):
    """Remembers the runner, and its folder if the user pointed at one. An empty folder goes back to detection."""
    folders = dict(settings.load()["runner_folders"])
    if folder:
        folders[ident] = str(at(ident, folder).folder)
    elif folder == "":
        folders.pop(ident, None)
    settings.change(runner=ident, runner_folders=folders)


def is_game(folder):
    return (pathlib.Path(folder) / paths.GAME_EXE).is_file()
