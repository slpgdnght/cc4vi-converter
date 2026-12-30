"""Where everything lives. The program's own files are never written to: all that changes goes to the data folder.

The data folder is, in this order:
  1. the one given with `--data <folder>` (kept in CC4VI_DATA, so that worker processes see the same one)
  2. `data` next to the program, for the portable version (it has a `portable.txt`) and when run from the source code
  3. the one chosen in Settings
  4. %LOCALAPPDATA%/CC4VI Converter/data
"""
import os
import pathlib
import sys

FROZEN = getattr(sys, "frozen", False)  # running as the .exe
ROOT = pathlib.Path(sys.executable).parent if FROZEN else pathlib.Path(__file__).resolve().parents[1]
RESOURCES = pathlib.Path(__file__).resolve().parent / "resources"
HOME = pathlib.Path(os.environ.get("LOCALAPPDATA") or pathlib.Path.home()) / "CC4VI Converter"
CHOICE = HOME / "data-folder.txt"  # the folder chosen in Settings


def find_data():
    """The data folder, and whether it can be changed in Settings."""
    if os.environ.get("CC4VI_DATA"):
        return pathlib.Path(os.environ["CC4VI_DATA"]).resolve(), False
    if not FROZEN or (ROOT / "portable.txt").is_file():
        return ROOT / "data", False
    try:
        return pathlib.Path(CHOICE.read_text("utf-8").strip()), True
    except OSError:
        return HOME / "data", True


def choose_data(folder):
    """Remembers the folder for the next start. The program does not move or delete anything."""
    HOME.mkdir(parents=True, exist_ok=True)
    fresh = CHOICE.with_suffix(".new")
    fresh.write_text(str(folder), encoding="utf-8")
    os.replace(fresh, CHOICE)


def is_data(folder):
    return (folder / "settings.json").is_file() or (folder / "library/library.db").is_file()


DATA, DATA_CAN_CHANGE = find_data()
LIBRARY = DATA / "library"        # imported garments, fits and retouching: the user's work
TOOLS = DATA / "tools"            # external programs, pinned to one version
REFERENCE = DATA / "reference"    # files of the user's own game: never share them
OUTPUT = DATA / "output"          # generated mods
RECORDS = DATA / "install"        # what was installed where, and backups
SETTINGS = DATA / "settings.json"
ERROR_LOG = DATA / "errors.log"

MODMEE = TOOLS / "modmee-0.43.8/modmee_garment.exe"
VICERPF = TOOLS / "vicerpf-0.17.0/vicerpf.exe"
# vicerpf shows and matches entries by name if the user has a name list of their own. Here they are always asked for by
# number, so it runs without any list.
VICERPF_ENV = {**os.environ, "VICERPF_NAMES": os.devnull}
TEXTURE_SCRIPTS = TOOLS / "vise-scripts/scripts/stream-texture"
GAME_EXE = "game_scarlett_master.exe"
