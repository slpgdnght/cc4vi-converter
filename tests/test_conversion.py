"""Conversion tests. The last ones use a real .package if there is one in the folder."""
import hashlib
import json
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cc4vi.converter import atlas, bodies, casp, convert, fitting, skeleton, textures, wardrobe  # noqa: E402
from test_inventory import fake_casp  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]

REAL = sorted((ROOT / "data/packages").glob("*T-Shirt.package"))


def read_glb(path):
    data = path.read_bytes()
    magic, version, total, size = struct.unpack_from("<4sIII", data)
    assert (magic, version, total) == (b"glTF", 2, len(data))
    return json.loads(data[20:20 + size]), data[28 + size:]


class ConversionTest(unittest.TestCase):
    def test_casp_links(self):
        part = casp.parse(fake_casp(6))
        self.assertEqual(part.lods, {0: [(0x015A1849, 0, 7)]})
        self.assertEqual(part.diffuse, (0x3453CF95, 0, 8))
        with self.assertRaises(ValueError):
            casp.parse(fake_casp(6) + b"x")

    def test_rle2(self):
        # Three blocks: empty, with its own alpha and opaque, plus an empty one (16x4).
        commands = struct.pack("<4H", 4, 5, 6, 4)
        p0 = 36 + len(commands)
        color, index = b"\x00\xf8\x00\xf8" * 2, bytes(8)
        alpha, alpha_index = b"\xff\xff", bytes(6)
        data = (b"DXT5RLE2" + struct.pack("<4H", 16, 4, 1, 0)
                + struct.pack("<5i", 36, p0, p0 + 8, p0 + 16, p0 + 18)
                + commands + color + index + alpha + alpha_index)
        image = textures.decode(0x3453CF95, data)
        self.assertEqual([image.getpixel((x, 0)) for x in (0, 4, 8, 12)],
                         [(0, 0, 0, 0), (255, 0, 0, 255), (255, 0, 0, 255), (0, 0, 0, 0)])

    def test_removes_only_transparent_faces(self):
        image = Image.new("RGBA", (8, 8), (9, 9, 9, 255))
        image.paste((0, 0, 0, 0), (0, 0, 4, 8))
        uv = np.array([[.05, .1], [.4, .1], [.05, .9], [.6, .1], [.9, .1], [.6, .9]])
        kept = convert.visible_faces(uv, np.array([[0, 1, 2], [3, 4, 5]]), image)
        self.assertEqual(kept.tolist(), [[3, 4, 5]])

    def test_skeleton_is_symmetric_and_omits_missing_bones(self):
        # Two points per joint: one on each side, halfway between the bone and its parent.
        points, weight = [], []
        for name in skeleton.NEEDED | {"LeftShoulder", "RightShoulder"}:
            index = skeleton.NAMES.index(name)
            parent = skeleton.NAMES.index(skeleton.TREE[name][0])
            side = {"L": 1, "R": -1}.get(name[0], 0)
            for shift in (-.01, .01) * 2:
                points.append((side * index / 50 + shift, 1, 0))
                weight.append(np.eye(len(skeleton.NAMES))[[index, parent]].mean(0))
        names, parents, places = skeleton.estimate(np.array(points), np.array(weight))
        self.assertNotIn("LeftLeg", names)
        self.assertEqual(names[parents[names.index("LeftHand")]], "LeftForeArm")
        left, right = places[names.index("LeftHand")], places[names.index("RightHand")]
        self.assertTrue(np.allclose(left, right * (-1, 1, 1)))
        self.assertIsNone(skeleton.estimate(np.array(points[:4]), np.array(weight[:4])))

    @unittest.skipUnless(REAL and fitting.TOOL.is_file(), "the .package or Modmee is missing")
    def test_real_fit(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = pathlib.Path(folder)
            convert.convert(REAL[0], folder, 1)
            fitted, image, notes = fitting.fit(
                folder / "variant_01.glb", folder / "fit", plugins=folder / "plugins")
        self.assertTrue(any("fitted by its bones" in n for n in notes), notes)
        self.assertFalse(fitted.real_body)
        self.assertLess(fitted.faces.max(), len(fitted.position))
        self.assertLessEqual(len(fitted.faces), 40000)
        self.assertEqual(image.size, (2048, 2048))
        # The print arrives: there are yellows and blues, not a plain colour.
        pixels = np.asarray(image.convert("RGB")).reshape(-1, 3).astype(int)
        self.assertGreater(((pixels[:, 0] - pixels[:, 2]) > 80).sum(), 5000)
        self.assertGreater(((pixels[:, 2] - pixels[:, 0]) > 80).sum(), 1000)

    def test_layout_check_allows_a_few_new_points_only(self):
        uv = np.random.default_rng(2).random((500, 2))
        self.assertTrue(fitting.same_layout(uv, np.concatenate([uv, uv[:80] - 0.017])))
        self.assertFalse(fitting.same_layout(uv, uv * 0.5))

    def test_two_sided_cloth_is_separated(self):
        one = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float)
        position = np.concatenate([one, one, one + 5, one + 5])  # two faces stuck together and a seam
        up = np.tile([0, 0, 1.0], (3, 1))
        moved = fitting.unstick(position, np.concatenate([up, -up, up, up]), 0.001)
        self.assertTrue(np.allclose(moved[:3] - moved[3:6], [0, 0, 0.002]))
        self.assertTrue((moved[6:] == position[6:]).all())

    def test_repack_keeps_every_colour_and_enlarges_the_print(self):
        # Two squares, one plain and one with a print, in a texture that is almost empty.
        noise = np.random.default_rng(1).integers(0, 255, (16, 16, 3), "u1")
        pixels = np.full((1024, 1024, 3), 40, "u1")
        pixels[100:228, 100:228] = np.kron(noise, np.ones((8, 8, 1), "u1"))
        pixels[500:628, 500:628] = (200, 30, 30)
        square = np.array([[0, 0], [128, 0], [128, 128], [0, 128]])
        uv = np.concatenate([square + 100, square + 500]) / 1024
        faces = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]])
        moved, image = atlas.repack(uv, faces, Image.fromarray(pixels))
        new = np.asarray(image)
        side = lambda a: np.ptp(a[:, 0])  # noqa: E731
        self.assertGreater(side(moved[:4]) * atlas.SIDE, 4 * 128)
        self.assertGreater(side(moved[:4]), side(moved[4:]))
        grid = (np.stack(np.meshgrid(np.arange(16), np.arange(16)), -1).reshape(-1, 2) + .5) / 16
        for part, color in ((moved[:4], noise.reshape(-1, 3)), (moved[4:], (200, 30, 30))):
            at = ((part[0] + grid * (part[2] - part[0])) * atlas.SIDE).astype(int)
            self.assertLess(np.abs(new[at[:, 1], at[:, 0]].astype(int) - color).max(), 12)

    def test_waist_moves_only_the_front_hem(self):
        points = np.array([[0, .9, .15], [0, 1.2, .15], [0, .9, -.15], [.3, .9, .15]])
        moved = fitting.clear_waist(points) - points
        self.assertAlmostEqual(moved[0, 2], .03)
        self.assertLess(np.abs(moved[1:]).max(), .001)

    def test_cuff_over_the_hand_ends_at_the_wrist(self):
        names = ["LeftForeArm", "LeftHand", "RightForeArm", "RightHand"]
        places = np.array([[.4, 1, 0], [.6, 1, 0], [-.4, 1, 0], [-.6, 1, 0]])
        for end, wrist in ((.65, .65), (.5, .6), (.9, .6)):  # covers the hand, short, glove
            cloth = np.array([[.45, 1, 0], [end, 1, 0], [-.45, 1, 0], [-end, 1, 0]])
            (_, _, moved), _ = skeleton.cuffs_at_wrist((names, [None] * 4, places), cloth)
            self.assertTrue(np.allclose(moved[[1, 3], 0], (wrist, -wrist)), end)

    @unittest.skipUnless(REAL and fitting.TOOL.is_file()
                         and (fitting.PLUGINS / "modmee_garments/reference").is_dir(),
                         "the .package, Modmee or the reference files are missing")
    def test_real_body_and_kit(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = pathlib.Path(folder)
            plugins = folder / "plugins"
            shutil.copytree(fitting.PLUGINS / "modmee_garments/reference",
                            plugins / "modmee_garments/reference")
            convert.convert(REAL[0], folder, 1)
            fitted, _, notes = fitting.fit(folder / "variant_01.glb", folder / "a", plugins=plugins)
            entry = fitting.save(folder / "a", plugins)
            self.assertEqual(len(list(entry.glob("additem-*/*.zdd"))), 6)
            self.assertEqual(len(list(entry.glob("additem-*/picture.ttpf"))), 1)
            # Modmee's converter accepts the garment with its gloss changed.
            record = (entry / "entry.txt").read_text(encoding="utf-8")
            manifest, = (p.parent / "manifest.txt" for p in entry.glob("additem-*/picture.ttpf"))
            self.assertIn(hashlib.sha256(manifest.read_bytes()).hexdigest(), record)
            for model in manifest.parent.glob("*.zdd"):  # cotton maps, not those of the vest
                data = model.read_bytes()
                for old, new in fitting.COTTON.items():
                    self.assertNotIn(old.to_bytes(8, "little"), data)
                    self.assertIn(new.to_bytes(8, "little"), data)
        self.assertTrue(fitted.real_body)
        # The cloth is not split around the print (there used to be about 27,000).
        self.assertLess(len(fitted.faces), 13000)
        self.assertFalse(any("stay inside" in n for n in notes), notes)

    @unittest.skipUnless(REAL, "there is no real .package in the folder")
    def test_real_package(self):
        before = hashlib.sha256(REAL[0].read_bytes()).digest()
        with tempfile.TemporaryDirectory() as folder:
            report, _ = convert.convert(REAL[0], pathlib.Path(folder), 1)
            self.assertEqual(len(report), 1)
            doc, body = read_glb(pathlib.Path(folder) / "variant_01.glb")
        arrays = []
        for a, kind, width in zip(doc["accessors"], ("<f4",) * 3 + ("<u4",), (3, 3, 2, 3)):
            start = doc["bufferViews"][a["bufferView"]]["byteOffset"]
            n = a["count"] * (1 if a["type"] == "SCALAR" else width)
            arrays.append(np.frombuffer(body, kind, n, start).reshape(-1, width))
        position, normal, uv, faces = arrays
        self.assertLess(faces.max(), len(position))
        self.assertTrue(np.allclose(np.linalg.norm(normal, axis=1), 1, atol=1e-3))
        self.assertTrue(np.isfinite(uv).all())
        # Faces look outwards, like their normals.
        t = position[faces]
        out = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        self.assertGreater(((out * normal[faces].mean(1)).sum(1) > 0).mean(), 0.95)
        self.assertEqual(hashlib.sha256(REAL[0].read_bytes()).digest(), before)


class NameList(unittest.TestCase):
    def test_vicerpf_runs_without_the_name_list_of_the_user(self):
        """With a list, vicerpf matches by name and what is asked for by number is not found (issue 1)."""
        done = subprocess.CompletedProcess([], 1, b"", b"stop here")
        with tempfile.TemporaryDirectory() as folder:
            game = pathlib.Path(folder)
            for name in ("game_scarlett_master.exe", "packs.rpf", "tool.exe"):
                (game / name).touch()
            with mock.patch.object(subprocess, "run", return_value=done) as run:
                with self.assertRaises(ValueError):
                    wardrobe.vicerpf(game, "ls")
                done.stderr = "stop here"
                with mock.patch.object(bodies, "TOOL", game / "tool.exe"), self.assertRaises(ValueError):
                    bodies.extract(game, game / "bodies")
        self.assertEqual([call.kwargs["env"]["VICERPF_NAMES"] for call in run.call_args_list], [os.devnull] * 2)


if __name__ == "__main__":
    unittest.main()
