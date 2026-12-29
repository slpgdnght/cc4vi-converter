"""Tests with a made-up .package. All of them: .venv\\Scripts\\python -m unittest discover tests"""
import pathlib
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cc4vi.converter import inventory  # noqa: E402


def fake_casp(body_type, age_gender=0x2010, version=52):
    """Smallest CAS Part with the field order of version 52, checked against real CC."""
    name = "garment".encode("utf-16-be")
    body = (bytes([len(name)]) + name + bytes(4 + 2 + 4 + 4 + 1 + 1 + 2)
            + struct.pack("<I", 1) + bytes(8)          # exclusions
            + bytes(8) + struct.pack("<IHI", 1, 1, 2)  # regions and tags
            + bytes(12 + 4 + 1) + struct.pack("<III", body_type, 0, age_gender)
            + bytes(4 + 12) + struct.pack("<BI", 1, 0xFF112233) + bytes(2 + 8 + 1)
            + bytes(4 + 8 + 8 + 8 + 44) + bytes(1) + bytes(6)
            + struct.pack("<BBIBBB", 1, 0, 0, 0, 1, 1)  # one level with mesh 1
            + bytes(1) + bytes([2]) + bytes(3 + 1 + 2 + 4 + 1 + 1 + 1 + 1))
    keys = struct.pack("<BQIIQIIQII", 3, 0, 0, 0, 7, 0, 0x015A1849, 8, 0, 0x3453CF95)
    return struct.pack("<III", version, 4 + len(body), 0) + body + keys


def fake_package(path, resources):
    body, index = b"", struct.pack("<I", 0)
    for i, raw in enumerate(resources):
        packed = zlib.compress(raw)
        index += struct.pack("<IIIIIIIHH", 0x034AEECB, 0, 0, i, 96 + len(body),
                             len(packed) | 0x80000000, len(raw), 0x5A42, 1)
        body += packed
    header = bytearray(96)
    header[:4] = b"DBPF"
    struct.pack_into("<II", header, 4, 2, 1)
    struct.pack_into("<I", header, 36, len(resources))
    struct.pack_into("<I", header, 44, len(index))
    struct.pack_into("<I", header, 64, 96 + len(body))
    path.write_bytes(bytes(header) + body + index)


class InventoryTest(unittest.TestCase):
    def test_classifies_and_keeps_original(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "a.package"
            fake_package(path, [fake_casp(6), fake_casp(2), fake_casp(7, 0x2004), b"broken"])
            before = path.read_bytes()
            rows = inventory.scan(path)
            self.assertEqual([r["state"] for r in rows],
                             ["clothing", "excluded", "incompatible", "error"])
            self.assertEqual(rows[0]["name"], "garment")
            self.assertEqual(path.read_bytes(), before)

    def test_bad_file_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "bad.package"
            path.write_bytes(b"not a package")
            self.assertEqual(inventory.scan(path)[0]["state"], "error")


if __name__ == "__main__":
    unittest.main()
