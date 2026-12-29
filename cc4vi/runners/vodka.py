"""VODKA. Its folders come from its launcher's settings."""
from cc4vi.runners import base
from cc4vi.runners.vodka_continued import VodkaContinued


class Vodka(VodkaContinued):
    id, name = "vodka", "VODKA"
    patterns, others = ("vodka*.exe",), ("vodka-continued*",)
    verified = False

    def places(self, game):
        exe = base.config_path(base.launcher_config("app.skuza.vodka"), "larpExe")
        return [*([exe.parent] if exe else []), base.LOCAL / "VODKA"]

    def data(self, folder):
        # Started without its launcher, it uses the folder shared by every LARP build.
        return [*super().data(folder), base.LOCAL / "larp/data"]


ADAPTER = Vodka()
