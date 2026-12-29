"""Library tests. The last one uses the real .package files of the folder."""
import csv
import hashlib
import json
import pathlib
import shutil
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cc4vi.converter import catalog, geom, naming, preview, skeleton  # noqa: E402
from made_up import collection  # noqa: E402
from test_inventory import fake_casp, fake_package  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]

REAL = sorted((ROOT / "data/packages").glob("*.package"))


class LibraryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.library = self.folder / "library"
        self.lines = []

    def run_import(self, *sources):
        return catalog.import_all(sources, self.library, lambda text, *_: self.lines.append(text))

    def rows(self):
        with catalog.connect(self.library) as base:
            return catalog.garments_of(base)

    def test_names(self):
        for stem, part, body, tags, expected in (
                ("[Creator] Oversized Layered Shirt v2", "", 6, set(),
                 ("Creator", naming.TOPS, "Oversized Layered Shirt")),
                ("Ana_fBottom_Baggy_Jeans", "ANA_yfBottom_Underwear_1", 7, {946, 1543},
                 ("Ana", naming.PANTS, "Baggy Jeans")),
                ("Eve_Dress_Passenger", "Eve_yfBody_X", 5, {375}, ("Eve", naming.DRESSES, "Passenger Dress")),
                ("X_yfBottom_MiniSkirt_V3", "X_yfBottom_1", 7, set(), ("X", naming.SKIRTS, "Mini Skirt")),
                ("Z_yfTop_Zip", "Z_yfTop_1", 6, {295, 944}, ("Z", naming.COATS, "Zip Jacket")),
                ("ABC_ymShoes_0123", "ABC_ymShoes_1", 8, {384}, ("ABC", naming.SHOES, "Shoes"))):
            author = naming.creator(part, stem)
            kind = naming.category(body, frozenset(tags), stem)
            self.assertEqual((author, kind, naming.commercial(stem, author, kind)), expected)
        self.assertEqual(naming.unique("Tee", {"tee", "tee 2"}), "Tee 3")

    def test_bad_files_do_not_stop_the_batch(self):
        fake_package(self.folder / "accessory.package", [fake_casp(12)])
        fake_package(self.folder / "no mesh.package", [fake_casp(6)])
        (self.folder / "broken.package").write_bytes(b"not a package")
        self.assertEqual(self.run_import(self.folder), (3, 3))
        garment, = self.rows()
        self.assertEqual(garment["state"], "error")
        self.assertEqual(json.loads(garment["detail"])[0][0], "error.recolour_official")
        with open(self.library / "report.csv", encoding="utf-8-sig", newline="") as f:
            states = sorted(r["State"] for r in csv.DictReader(f, delimiter=";"))
        self.assertEqual(states, ["Error", "error", "left out"])
        # The one that failed is tried again; the others are not.
        self.assertEqual(self.run_import(self.folder), (3, 1))

    def test_manual_changes_survive_and_duplicates_are_reported(self):
        first = self.folder / "Tee_one.package"
        fake_package(first, [fake_casp(6)])
        self.run_import(first)
        ident = self.rows()[0]["id"]
        catalog.edit(self.library, ident, name="Night Tee", category=naming.COATS, note="try it")
        fake_package(first, [fake_casp(6), fake_casp(2)])  # the file changes, the garment does not
        shutil.copyfile(first, self.folder / "Tee_two.package")
        self.run_import(first, self.folder / "Tee_two.package")
        row, = self.rows()
        self.assertEqual((row["name"], row["category"], row["note"]), ("Night Tee", naming.COATS, "try it"))
        self.assertTrue(any("duplicate of" in line for line in self.lines), self.lines)
        for wrong in ({"category": "hats"}, {"state": "done"}):
            with self.assertRaises(ValueError):
                catalog.edit(self.library, ident, **wrong)
        catalog.edit(self.library, ident, name="")
        self.assertNotEqual(self.rows()[0]["name"], "Night Tee")

    def test_unknown_bone_follows_its_neighbour(self):
        thigh = skeleton.fnv32("b__L_Thigh__")
        mesh = geom.Mesh(np.zeros((2, 3)), None, None, np.array([[0, 1], [0, 1]]),
                         np.array([[.6, .4], [1, 0]]), None, (thigh, 0x12345678))
        weight = skeleton.weights(mesh)
        self.assertTrue(np.allclose(weight[:, skeleton.NAMES.index("LeftUpLeg")], 1))

    def test_one_trace_paints_every_colour(self):
        square = np.array([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]], float)
        normal, uv = np.tile((0, 0, 1.), (4, 1)), (square[:, :2] + 1) / 2
        faces = np.array([[0, 1, 2], [0, 2, 3]])
        seen = preview.trace(square, normal, uv, faces, Image.new("RGBA", (4, 4), (1, 1, 1, 255)), 64)
        for color in ((200, 10, 10), (10, 10, 200)):
            out = preview.paint(seen, Image.new("RGBA", (4, 4), (*color, 255)))
            self.assertEqual(out.size, (128, 64))
            self.assertLess(np.abs(np.subtract(out.getpixel((32, 32)), color)).max(), 3)
            self.assertEqual(out.getpixel((0, 0)), (222, 222, 224))

    def test_made_up_clothes_are_read_whole(self):
        sources = collection(self.folder)
        self.assertEqual(self.run_import(*sources), (3, 3))
        found = {r["name"]: (r["category"], r["characters"], r["variants"], r["state"], r["creator"]) for r in self.rows()}
        self.assertEqual(found, {"Plaid Pleated Skirt": ("skirts", "Lucia", 6, "pending", "CC4VI Demo"),
                                 "Striped Summer Dress": ("dresses", "Lucia", 4, "pending", "CC4VI Demo"),
                                 "Polka Dot Skirt": ("skirts", "Lucia", 5, "pending", "CC4VI Demo")})
        for covers in (self.library / "garments").iterdir():
            self.assertTrue((covers / "cover.jpg").is_file())

    @unittest.skipUnless(REAL, "there is no real .package in the folder")
    def test_real_packages(self):
        before = [hashlib.sha256(p.read_bytes()).digest() for p in REAL]
        self.run_import(*REAL)
        rows = self.rows()
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual(row["state"], "pending", row["detail"])
            views = sorted(p.name for p in (self.library / "garments" / row["id"]).iterdir())
            self.assertEqual(len(views), row["variants"] + 1)
        page = (self.library / "gallery.html").read_text("utf-8")
        self.assertNotIn("/*DATA*/null", page)
        self.assertEqual([hashlib.sha256(p.read_bytes()).digest() for p in REAL], before)


if __name__ == "__main__":
    unittest.main()
