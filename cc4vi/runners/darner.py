"""Darner. It usually sits in the game folder, and may keep VISE in its `native` folder."""
import os
import pathlib

from cc4vi.runners import base


class Darner(base.Adapter):
    id, name = "darner", "Darner"
    patterns = ("darner*.exe",)

    def places(self, game):
        return [*([game, game / "darner"] if game else []), base.LOCAL / "darner", base.LOCAL / "Programs/darner"]

    def home(self, folder):
        return folder / "native" if (folder / "native/xinput1_4.dll").is_file() else folder

    def data(self, folder):
        chosen = os.environ.get("DARNER_DATA_DIR")
        return [base.LOCAL / "darner/data", folder / "data", *([pathlib.Path(chosen)] if chosen else [])]


ADAPTER = Darner()
