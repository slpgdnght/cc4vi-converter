"""Tequila. Its launcher has its own switches for mods, and may put a VISE of its own in `native`."""
from cc4vi.runners import base


class Tequila(base.Adapter):
    id, name = "tequila", "Tequila"
    patterns = ("tequila*.exe",)

    def places(self, game):
        exe = base.config_path(base.launcher_config("app.tequila.launcher"), "larpExe")
        return [*([exe.parent] if exe else []), base.LOCAL / "Tequila", base.LOCAL / "Programs/Tequila"]

    def data(self, folder):
        chosen = base.config_path(base.launcher_config("app.tequila.launcher"), "dataDir")
        return [folder / "data", base.ROAMING / "app.tequila.launcher/data", *([chosen] if chosen else [])]

    def notes(self, folder):
        own = (folder / "native/vise_core.dll").is_file()
        return ["runner.note.tequila", *(["runner.note.tequila_native"] if own else [])]


ADAPTER = Tequila()
