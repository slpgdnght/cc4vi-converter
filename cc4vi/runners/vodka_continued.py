"""VODKA-Continued. Verified: the converted clothes were seen in game with it (VISE 1.2.1, game 1.0.2.1)."""
from cc4vi.runners import base


class VodkaContinued(base.Adapter):
    id, name = "vodka_continued", "VODKA-Continued"
    patterns = ("vodka-continued*.exe",)
    verified = True

    def places(self, game):
        exe = base.config_path(base.launcher_config("app.skuza.vodka"), "larpExe")
        return [*([exe.parent] if exe else []), base.LOCAL / "vodka-continued"]

    def data(self, folder):
        chosen = base.config_path(base.launcher_config("app.skuza.vodka"), "dataDir")
        return [folder / "data", base.ROAMING / "app.skuza.vodka/data", *([chosen] if chosen else [])]

    def notes(self, folder):
        off = (base.launcher_config("app.skuza.vodka").get("launch") or {}).get("disableNativeMods") is True
        return ["runner.note.mods_off"] if off else []


ADAPTER = VodkaContinued()
