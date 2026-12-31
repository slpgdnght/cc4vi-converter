"""The fixes of 1.2.0: new versions, certificates, copies the user has, jackets in other slots and hidden bodies."""
import io
import json
import pathlib
import ssl
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cc4vi import VERSION, runners  # noqa: E402
from cc4vi.components import base, tools, updates  # noqa: E402
from cc4vi.converter import bodies, engine, naming, wardrobe  # noqa: E402


def answer(version, digest="sha256:" + "a" * 64):
    return io.BytesIO(json.dumps({"tag_name": f"v{version}", "assets": [
        {"name": updates.INSTALLER, "digest": digest, "size": 3, "browser_download_url": "https://x/s.exe"}]}).encode())


class Updates(unittest.TestCase):
    def test_only_a_newer_version_is_offered(self):
        with mock.patch.object(base, "open_url", return_value=answer(VERSION)):
            self.assertIsNone(updates.newer())
        with mock.patch.object(base, "open_url", return_value=answer("99.0.0")):
            self.assertEqual(updates.newer().version, "99.0.0")

    def test_an_installer_without_a_hash_is_refused(self):
        with mock.patch.object(base, "open_url", return_value=answer("99.0.0", "")):
            with self.assertRaises(ValueError):
                updates.newer()

    def test_a_rejected_certificate_is_left_to_windows(self):
        refused = urllib.error.URLError(ssl.SSLCertVerificationError("no"))
        with mock.patch("urllib.request.urlopen", side_effect=refused), \
                mock.patch.object(base, "open_with_windows", return_value="curl") as other:
            self.assertEqual(base.open_url("https://example.org"), "curl")
        other.assert_called_once()


class Copies(unittest.TestCase):
    def test_a_copy_in_the_runner_is_recognised(self):
        with tempfile.TemporaryDirectory() as folder:
            home = pathlib.Path(folder)
            plugins = home / "plugins/modmee_core"
            plugins.mkdir(parents=True)
            (plugins / "a.exe").write_bytes(b"same")
            tool = tools.Tool("t", "T", "1", {"in/a.exe": ("t/a.exe", base.hashlib.sha256(b"same").hexdigest())},
                              installed_in="plugins/modmee_core")
            runner = mock.Mock(home=home, folder=home)
            with mock.patch.object(runners, "current", return_value=runner), \
                    mock.patch.object(runners, "game_folder", return_value=None):
                self.assertEqual(tool.copies(), ({"in/a.exe": plugins / "a.exe"}, []))
                (plugins / "a.exe").write_bytes(b"other build")
                self.assertEqual(tool.copies(), ({}, [plugins]))


class Clothes(unittest.TestCase):
    def test_a_jacket_in_the_hat_slot_is_a_top(self):
        self.assertEqual(naming.worn_on_top(1, "Maker_yfTop_Nude_1", "[Maker] Rider jacket_V2 (Male)"), 6)
        self.assertEqual(naming.worn_on_top(1, "Maker_yfHat_Cap_1", "Jacket cap"), 1)
        self.assertEqual(naming.worn_on_top(1, "Maker_yfTop_Nude_1", "Sailor hat"), 1)
        self.assertEqual(naming.worn_on_top(2, "Maker_yfTop_Nude_1", "Hooded jacket hair"), 2)

    def test_skin_with_no_cloth_over_it_is_noticed(self):
        height = np.linspace(-0.2, 0.2, 200)
        skin = np.stack([np.zeros(200), height, np.zeros(200)], 1)
        body = bodies.Body(position=skin, normal=np.tile([0.0, 0, 1], (200, 1)), faces=None,
                           bone=np.full((200, 1), bodies.joaat("SKEL_Pelvis"), "<u4"), weight=np.ones((200, 1)),
                           names=["SKEL_Pelvis"], places=None)
        cloth = np.array([[-1, -1, 0.02], [1, -1, 0.02], [0, 1.0, 0.02]])
        face = np.array([[0, 1, 2]])
        self.assertEqual(bodies.covered(body, cloth, face, -0.2, 0.2), 1.0)
        self.assertEqual(bodies.covered(body, cloth - [0, 1.5, 0], face, -0.2, 0.2), 0.0)

    def test_short_trousers_still_hide_hips_and_thighs(self):
        row = {"category": "Pants / Shorts", "adjustments": "{}"}
        with mock.patch.object(engine, "place_of", return_value="pants"):
            self.assertEqual(engine.body_choices(row, "jason"), ("auto", "all", "hips", "full"))
            self.assertEqual(engine.under(row | {"adjustments": '{"body": {"jason": "hips"}}'}, "jason", "pants", None),
                             "hips")
        for who, places in wardrobe.PLACES.items():
            garment = wardrobe.Garment("k", "n", None, who=who, place="pants", under="hips")
            self.assertEqual(wardrobe.parent_for(garment), places["shorts"]["base"])
            self.assertIsNone(wardrobe.parent_for(garment._replace(under="")))

    def test_a_dress_can_take_the_underwear_off(self):
        row = {"category": "Dresses", "adjustments": "{}"}
        with mock.patch.object(engine, "place_of", return_value="dresses"):
            self.assertEqual(engine.body_choices(row, "lucia"), ("auto", "all", "underwear", "full"))
        for choice, given in (("all", "bare"), ("underwear", "all"), ("full", "")):
            chosen = row | {"adjustments": '{"body": {"lucia": "%s"}}' % choice}
            self.assertEqual(engine.under(chosen, "lucia", "dresses", None), given)

    def test_every_open_record_belongs_to_a_known_place(self):
        for places in wardrobe.PLACES.values():
            for place in places.values():
                self.assertRegex(place.get("open", "0x00000000"), r"^0x[0-9A-F]{8}$")


if __name__ == "__main__":
    unittest.main()
