"""Finding runners, with made-up folders."""
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cc4vi import paths, runners, settings  # noqa: E402
from cc4vi.runners import base  # noqa: E402


class RunnersTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name).resolve()
        self.local, self.roaming, self.game = (self.folder / n for n in ("local", "roaming", "game"))
        for owner, name, value in ((base, "LOCAL", self.local), (base, "ROAMING", self.roaming),
                                   (paths, "SETTINGS", self.folder / "settings.json")):
            patch = mock.patch.object(owner, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.program(self.game / paths.GAME_EXE)
        settings.change(game_folder=str(self.game))

    @staticmethod
    def program(file):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"MZ")

    def found(self):
        return {r.adapter.id: r for r in runners.detect()}

    def test_nothing_installed(self):
        self.assertEqual(self.found(), {})
        self.assertIsNone(runners.current())
        with self.assertRaises(ValueError):
            runners.needed()

    def test_each_runner_is_told_from_the_others(self):
        self.program(self.local / "vodka-continued/vodka-continued.exe")
        self.program(self.local / "vodka-continued/vodka-continued-launcher.exe")
        self.program(self.local / "VODKA/vodka.exe")
        self.program(self.local / "LarpCity/bin/larp.exe")
        self.program(self.game / "darner.exe")
        self.program(self.local / "Tequila/tequila-launcher.exe")  # only the launcher: it is not the runner
        found = self.found()
        self.assertEqual(set(found), {"vodka_continued", "vodka", "larp", "darner"})
        self.assertEqual([p.name for p in found["vodka_continued"].programs], ["vodka-continued.exe"])
        self.assertEqual(runners.current().adapter.id, "vodka_continued")  # the verified one goes first
        self.program(self.local / "Tequila/tequila.exe")
        self.assertIn("tequila", self.found())

    def test_places_come_from_the_launcher_settings(self):
        self.program(self.folder / "elsewhere/vodka.exe")
        (self.folder / "data/7/saves").mkdir(parents=True)
        config = self.roaming / "app.skuza.vodka/launcher-config.json"
        config.parent.mkdir(parents=True)
        config.write_text(json.dumps({"paths": {"larpExe": str(self.folder / "elsewhere/vodka.exe"),
                                                "dataDir": str(self.folder / "data")},
                                      "launch": {"disableNativeMods": True}}))
        vodka = self.found()["vodka"]
        self.assertEqual(vodka.folder, self.folder / "elsewhere")
        self.assertEqual(vodka.saves(), [self.folder / "data/7/saves"])
        self.assertEqual(vodka.adapter.notes(vodka.folder), ["runner.note.mods_off"])

    def test_darner_keeps_vise_in_native_if_it_is_there(self):
        self.program(self.game / "darner.exe")
        self.assertEqual(self.found()["darner"].home, self.game)
        self.program(self.game / "native/xinput1_4.dll")
        self.assertEqual(self.found()["darner"].home, self.game / "native")

    def test_choice_by_hand(self):
        self.program(self.folder / "new/future-runner.exe")
        runners.choose("other", self.folder / "new")
        self.assertEqual(runners.needed().home, self.folder / "new")
        with self.assertRaises(ValueError):  # the game is not a runner
            runners.choose("other", self.game)
        with self.assertRaises(ValueError):
            runners.choose("darner", self.folder / "new")
        self.assertEqual(runners.current().adapter.id, "other")
        runners.choose("other", "")  # back to detection, which never finds this one
        self.assertIsNone(runners.current())


if __name__ == "__main__":
    unittest.main()
