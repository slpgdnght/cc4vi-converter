"""LARP and its builds, such as LARPCity. The program may be in the `bin` folder next to its launcher."""
import os
import pathlib

from cc4vi.runners import base


class Larp(base.Adapter):
    id, name = "larp", "LARP / LARPCity"
    patterns = ("larp*.exe",)

    def places(self, game):
        roots = [base.LOCAL / "LarpCity", base.LOCAL / "Larp", base.LOCAL / "larp", base.LOCAL / "Programs/LarpCity"]
        built = (base.LOCAL / "AmericasLauncher/sources").glob("*/target/release")
        found = [p for root in roots for p in (root, root / "bin", root / "Larp/bin")]
        return [*found, *built, *([game] if game else [])]

    def data(self, folder):
        chosen = os.environ.get("LARP_DATA_DIR")
        return [base.LOCAL / "larp/data", folder / "data", folder.parent / "data",
                *([pathlib.Path(chosen)] if chosen else [])]


ADAPTER = Larp()
