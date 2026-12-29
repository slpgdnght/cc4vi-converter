"""Engine and mod installer tests, with made-up folders: no real runner is touched."""
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cc4vi import runners  # noqa: E402
from cc4vi.converter import catalog, engine, fitting, mod_install, naming  # noqa: E402
from cc4vi.runners import base  # noqa: E402
from test_inventory import fake_casp, fake_package  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]


class FakeRunner(base.Adapter):
    id, name, patterns = "fake", "Fake runner", ("fake-runner.exe",)


class EngineTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.home, self.records = self.folder / "runner", self.folder / "records"
        self.runner = runners.Runner(FakeRunner(), self.home)
        for file in ("packages/other/a.txt", "data/1/saves/game.bin", "programs/x.txt"):
            (self.home / file).parent.mkdir(parents=True)
            (self.home / file).write_text(file)
        self.mod = self.folder / "mod"
        self.mod.mkdir()
        (self.mod / "one.txt").write_text("one")
        (self.home / "fake-runner.exe").write_bytes(b"")
        closed = mock.patch.object(base, "processes", return_value=[])
        self.running = closed.start()
        self.addCleanup(closed.stop)

    def places(self):
        return self.runner, self.records

    def test_install_update_and_remove(self):
        before = mod_install.tree(self.home)
        copies = mod_install.install(self.mod, *self.places())
        self.assertEqual((copies / "1-1/game.bin").read_text(), "data/1/saves/game.bin")
        (self.mod / "two.txt").write_text("two")
        mod_install.install(self.mod, *self.places())
        self.assertEqual(mod_install.tree(self.home / "packages/sims_cc"), mod_install.tree(self.mod))
        self.assertTrue(mod_install.status(self.runner, self.records)["intact"])
        self.assertEqual(mod_install.uninstall(*self.places())[0], True)
        self.assertEqual(mod_install.tree(self.home), before)
        self.assertEqual(mod_install.uninstall(*self.places()), (False, None))

    def test_refuses_when_unsafe(self):
        mod_install.install(self.mod, *self.places())
        self.running.return_value = ['"Fake-Runner.exe","1","Console","1","9 K"']
        with self.assertRaisesRegex(ValueError, "Close the game"):
            mod_install.uninstall(*self.places())
        self.running.return_value = []
        strange = self.home / "packages/sims_cc/strange.txt"
        strange.write_text("someone else's")
        for action in (lambda: mod_install.install(self.mod, *self.places()), lambda: mod_install.uninstall(*self.places())):
            with self.assertRaisesRegex(ValueError, "did not put there"):
                action()
        self.assertTrue(strange.is_file())

    def test_places(self):
        def row(kind, name="X"):
            return {"category": kind, "name": name}
        self.assertEqual(engine.check_place(row(naming.PANTS, "Denim Shorts"), "jason"), "shorts")
        self.assertEqual(engine.check_place(row(naming.DRESSES), "lucia"), "dresses")
        self.assertEqual(engine.check_place(row(naming.SKIRTS), "lucia"), "skirts")
        self.assertEqual(engine.check_place(row(naming.SHOES, "Chunky Boots"), "jason"), "boots")
        self.assertEqual(engine.check_place(row(naming.SHOES, "Low Sneakers"), "lucia"), "shoes")
        for kind, who in ((naming.DRESSES, "jason"), (naming.SKIRTS, "jason"), (naming.OTHER, "lucia")):
            with self.assertRaises(ValueError):
                engine.check_place(row(kind), who)

    def test_choice_keeps_its_key(self):
        fake_package(self.folder / "Ana_Tee.package", [fake_casp(6)])
        library = self.folder / "library"
        catalog.import_all([self.folder / "Ana_Tee.package"], library, lambda *_: None)
        with catalog.connect(library) as db:
            ident = catalog.garments_of(db)[0]["id"]
        engine.choose(library, ident, "jason", [1, 2])
        with catalog.connect(library) as db, db:
            db.execute("UPDATE mod SET key='purity' WHERE variant=1")
        engine.choose(library, ident, "jason", [1, 3])
        self.assertEqual({c["variant"]: c["key"] for c in engine.chosen(library)},
                         {1: "purity", 3: f"{ident}_03_jason"})

    def test_adjust_lines(self):
        self.assertIn("offset 0.0000 -0.0500 0.0000", fitting.Adjust(front=0.05).plan())
        self.assertIn("over 12", fitting.Adjust(room=12).plan())
        self.assertFalse([x for x in fitting.Adjust().plan() if x.startswith("over")])

    def test_a_fit_survives_moving_the_project(self):
        plan = b"Modmee garment plan 1\nsource C:\\old\\garment.glb\nsex 1\nregion 0 112233\nlabel Tee\nend\n"
        job = self.folder / "job"
        job.mkdir()
        (job / "plan.txt").write_bytes(plan)
        (job / "fit.txt").write_bytes(b"plan_sha256 %b\nshape_key %b\n" % (fitting.plan_hash(plan), fitting.shape_key(plan)))
        fitting.point_to_source(job)
        new = (job / "plan.txt").read_bytes()
        self.assertEqual(new, plan.replace(b"C:\\old", str(job).encode()))
        self.assertEqual((job / "fit.txt").read_bytes(),
                         b"plan_sha256 %b\nshape_key %b\n" % (fitting.plan_hash(new), fitting.shape_key(new)))


if __name__ == "__main__":
    unittest.main()
