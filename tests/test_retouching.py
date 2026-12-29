"""Tests of retouching, physique and collections, with a made-up cloth and body."""
import pathlib
import struct
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cc4vi.converter import bodies, catalog, engine, fitting, retouching  # noqa: E402
from test_inventory import fake_casp, fake_package  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]


def cloth(side=12, stretch=1.0):
    """A square cloth of 1 m with a seam in the middle and a loose button, like a fit.mgf."""
    kind = np.dtype([("position", "<f4", 3), ("normal", "<f4", 3), ("uv", "<f4", 2), ("region", "u1"),
                     ("weld", "<u4"), ("joint", "<u4", 8), ("weight", "<f4", 8)])
    spots, faces = [], []
    for left, right in ((0, side // 2), (side // 2, side)):  # both halves repeat the points of the seam
        start, wide = len(spots), right - left + 1
        spots += [(x / side, y / side) for y in range(side + 1) for x in range(left, right + 1)]
        for y in range(side):
            for x in range(wide - 1):
                a = start + y * wide + x
                faces += [(a, a + 1, a + wide), (a + 1, a + wide + 1, a + wide)]
    button = len(spots)
    vertices = np.zeros(button + 3, kind)
    spots = np.array(spots)
    vertices["position"][:button] = np.c_[(spots[:, 0] - 0.5) * stretch, np.zeros(button), spots[:, 1]]
    vertices["position"][button:] = [(0.2, -0.05, 0.5), (0.22, -0.05, 0.5), (0.2, -0.05, 0.52)]
    vertices["position"][button:, 0] *= stretch
    vertices["normal"] = (0, -1, 0)
    vertices["uv"][:button] = spots
    vertices["uv"][button:] = 2
    vertices["joint"][:, 0], vertices["weight"][:, 0] = bodies.joaat("BM_L_Bicep"), 1
    faces = np.array(faces + [(button, button + 1, button + 2)], "<u4").ravel()
    head = b"MGF1" + struct.pack("<9I", 2, 0, 0, 0, len(vertices), len(faces) // 3, 0, 0, 0) + bytes(52)
    empty = np.zeros(0, "u1"), np.zeros(0, "<f4"), np.zeros(0, "<u4")
    return fitting.join_fit(head, vertices, faces, *empty)


class SheetTest(unittest.TestCase):
    def setUp(self):
        self.sheet = retouching.Sheet(cloth())
        self.place = np.array((0.0, 0.5, 0.0))

    def test_untouched_is_identical(self):
        self.assertEqual(self.sheet.data(), cloth())
        self.assertFalse(self.sheet.changed())

    def test_push_keeps_seam_closed(self):
        self.sheet.remember()
        self.sheet.push(self.sheet.reach(self.sheet.position, self.place, 0.3), (0, 0, 0.1))
        fitted = fitting.read_fit(self.sheet.data())
        self.assertAlmostEqual(float(fitted.position[:, 2].max()), 0.1, 2)
        seam = fitted.position[np.abs(self.sheet.base.position[:, 0]) < 1e-6]
        self.assertEqual(len(np.unique(np.round(seam, 5), axis=0)), len(seam) // 2)
        np.testing.assert_allclose(np.linalg.norm(fitted.normal, axis=1), 1, atol=1e-4)
        rough = np.abs(np.diff(np.sort(self.sheet.offset[:, 2]))).max()
        self.sheet.smooth(np.ones(len(self.sheet.rest)))
        self.assertLess(self.sheet.offset[:, 2].max(), 0.1)
        self.assertGreater(rough, 0)
        self.sheet.undo()
        self.assertEqual(self.sheet.data(), cloth())

    def test_erase(self):
        count = len(self.sheet.faces)
        start, way = np.array((0.205, 0.505, 1.0)), np.array((0.0, 0.0, -1.0))
        place, face = retouching.hit(start, way, self.sheet.position, self.sheet.faces)
        self.assertAlmostEqual(place[2], 0.05, 5)
        self.sheet.erase_piece(self.sheet.face_at(face))
        self.assertEqual(len(self.sheet.faces), count - 1)  # only the button
        self.sheet.erase(self.sheet.position, self.place, 0.2)
        fitted = fitting.read_fit(self.sheet.data())
        self.assertEqual(len(fitted.faces), len(self.sheet.faces))
        self.assertLess(len(fitted.position), len(self.sheet.base.position))
        with self.assertRaisesRegex(ValueError, "whole garment"):
            self.sheet.erase(self.sheet.position, self.place, 9)
        self.assertIsNone(retouching.hit(start + (5, 0, 0), way, self.sheet.position, self.sheet.faces))

    def test_edits_survive_another_size(self):
        self.sheet.push(self.sheet.reach(self.sheet.position, self.place, 0.3), (0, 0, 0.1))
        self.sheet.erase(self.sheet.position, np.array((0.4, 0.9, 0.0)), 0.1)
        with tempfile.TemporaryDirectory() as folder:
            file = pathlib.Path(folder) / "r.npz"
            self.sheet.save(file)
            wider = retouching.Sheet(cloth(stretch=1.2), file)
        np.testing.assert_allclose(wider.offset[wider.group], self.sheet.offset[self.sheet.group], atol=1e-9)
        np.testing.assert_array_equal(wider.gone, self.sheet.gone)


class PhysiqueTest(unittest.TestCase):
    def body(self):
        names = ["SKEL_Pelvis", "SKEL_Spine1", "SKEL_Spine3", "SKEL_Neck0", "BM_L_Bicep", "SKEL_Head"]
        places = [(0, 1, 0), (0, 1.1, 0), (0, 1.3, 0), (0, 1.5, 0), (0.4, 1.4, 0), (0, 1.7, 0)]
        for side, sign in (("L", 1), ("R", -1)):
            for name, place in (("UpperArm", (0.2, 1.4, 0)), ("Forearm", (0.5, 1.4, 0)), ("Hand", (0.8, 1.4, 0)),
                                ("Thigh", (0.1, 1, 0)), ("Calf", (0.1, 0.5, 0)), ("Foot", (0.1, 0.1, 0))):
                names.append(f"SKEL_{side}_{name}")
                places.append((place[0] * sign, *place[1:]))
        points = np.array([(0.4, 1.45, 0), (0.0, 1.8, 0.1)])
        bone = np.array([[bodies.joaat("BM_L_Bicep")], [bodies.joaat("SKEL_Head")]], "<u4")
        return bodies.Body(points, points, np.zeros((0, 3), int), bone, np.ones((2, 1)), names, np.array(places))

    def test_grows_from_the_arm_and_leaves_the_head(self):
        self.assertEqual(bodies.joaat("a"), 0xCA2E9442)
        body = self.body()
        moves = bodies.pushes(body, body.position, body.bone, body.weight)
        same, big, thin = (bodies.reshape(body.position, moves, p) for p in
                           ({}, {"muscle": 1}, {"weight/arms": -1}))
        np.testing.assert_array_equal(same, body.position)
        np.testing.assert_allclose(big[0], (0.4, 1.465, 0), atol=1e-6)
        self.assertLess(thin[0, 1], 1.45)
        np.testing.assert_array_equal(big[1], body.position[1])

    def test_limits(self):
        self.assertEqual(max(bodies.amounts({"weight": 1, "weight/arms": 1}).values()), 1.5)


class CollectionTest(unittest.TestCase):
    def test_collections_decide_what_travels(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = pathlib.Path(folder)
            for number, name in enumerate(("Ana_Tee", "Ana_Shirt"), 1):
                fake_package(folder / f"{name}.package", [fake_casp(6)] * number)
            library = folder / "library"
            catalog.import_all([folder], library, lambda *_: None)
            with catalog.connect(library) as base:
                one, two = (r["id"] for r in catalog.garments_of(base))
            for ident in (one, two):
                engine.choose(library, ident, "jason", [1])
            going = lambda: {c["garment"] for c in engine.playable(library)}
            catalog.set_collection(library, "Summer")
            catalog.collect(library, "Summer", [one])
            self.assertEqual(going(), {one, two})
            catalog.set_collection(library, "Summer", active=False)
            self.assertEqual(going(), {two})
            catalog.set_collection(library, "Night")
            catalog.collect(library, "Night", [one])  # one that is on is enough
            self.assertEqual(going(), {one, two})
            for wrong in ("summer", "  "):
                with self.assertRaises(ValueError):
                    catalog.set_collection(library, wrong)
            catalog.set_collection(library, "Summer", new_name="Beach")
            found = {g["name"]: g for g in catalog.collections_of(library)}
            self.assertEqual((found["Beach"]["garments"], found["Beach"]["active"]), ({one}, False))
            catalog.delete_collection(library, "Night")
            self.assertEqual([g["name"] for g in catalog.collections_of(library)], ["Beach"])
            self.assertEqual(len(engine.chosen(library)), 2)


if __name__ == "__main__":
    unittest.main()
