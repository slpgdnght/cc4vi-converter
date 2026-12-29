"""LRLE tests. We have no CC with this format: the textures are encoded here following LRLE.cs."""
import pathlib
import struct
import sys
import unittest

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cc4vi.converter import dbpf, textures  # noqa: E402


def number(value, code, bits):
    """The same split into 7-bit bytes as SetPixelRunLength, SetRepeatRunLength and SetColorIndex."""
    room = 7 - bits
    out, value = [(value & (1 << room) - 1) << bits | code], value >> room
    while value:
        out[-1] |= 0x80
        out.append(value & 0x7F)
        value >>= 7
    return bytes(out)


def blocks(image):
    height, width = image.shape[:2]
    cut = image[..., [2, 1, 0, 3]].reshape(height // 4, 4, width // 4, 4, 4).transpose(0, 2, 1, 3, 4)
    return [bytes(p) for p in cut.reshape(-1, 4)]


def runs(pixels):
    start = 0
    for i in range(1, len(pixels) + 1):
        if i == len(pixels) or pixels[i] != pixels[start]:
            yield pixels[start], i - start
            start = i


def wrap(image, version, body, palette=b""):
    return struct.pack("<4s4sHHIII", b"LRLE", version, image.shape[1], image.shape[0], 2, 0, len(body)) \
        + palette + body + b"small mip"


def v2(image):
    pixels = blocks(image)
    colors = list(dict.fromkeys(pixels))
    body, loose = b"", []

    def flush():
        nonlocal body, loose
        if loose:
            half = len(loose) // 2  # some through the palette and some loose, to go both ways
            body += number(half, 1, 2) + b"".join(number(colors.index(p), 0, 0) for p in loose[:half])
            body += number(len(loose) - half, 3, 2) + b"".join(loose[half:])
        loose = []

    for color, count in runs(pixels):
        if count < 3:
            loose += [color] * count
            continue
        flush()
        index = colors.index(color)
        if count % 5 == 0:
            body += number(count, 6, 3) + color
        elif index < 256:
            body += number(count, 2, 3) + bytes([index])
        else:
            body += number(count, 4, 3) + struct.pack("<H", index)
    flush()
    return wrap(image, b"V002", body, struct.pack("<I", len(colors)) + b"".join(colors))


def v1(image):
    body, pixels = b"", blocks(image)
    for turn, (color, count) in enumerate(runs(pixels)):
        if color == bytes(4):
            body += number(count, 0, 2)
        elif count > 60 or turn % 3 == 0:
            body += number(count, 2, 2) + color
        elif turn % 3 == 1:
            body += bytes([count << 2 | 1]) + color * count
        else:  # separate channels: one copied and three repeated
            body += bytes([count << 2 | 3, count << 1 | 1 if count < 64 else 0]) + color[:1] * count
            for value in color[1:]:
                body += (bytes([count << 2 | 2]) if count < 32 else bytes([(count & 31) << 2 | 0x82, count >> 5])) + bytes([value])
    return wrap(image, bytes(4), body)


def picture(side=64):
    rng = np.random.default_rng(5)
    image = np.zeros((side, side * 2, 4), "u1")
    image[:, side // 2:] = (200, 30, 60, 255)
    image[8:40, 40:100] = rng.integers(0, 256, (32, 60, 4))
    image[44:60, 4:120] = np.repeat(rng.integers(0, 256, (16, 29, 4)), 4, 1)
    return image


class LrleTest(unittest.TestCase):
    def test_both_versions(self):
        image = picture()
        for encode in (v1, v2):
            with self.subTest(encode.__name__):
                out = textures.decode(dbpf.LRLE, encode(image))
                np.testing.assert_array_equal(np.asarray(out), image)

    def test_damaged(self):
        data = v2(picture())
        head = struct.unpack_from("<I", data, 20)[0]
        for wrong in (b"DXT5" + data[4:], data[:8] + struct.pack("<H", 256) + data[10:],
                      data[:20] + struct.pack("<I", head // 2) + data[24:]):
            with self.assertRaisesRegex(ValueError, "LRLE"):
                textures.decode(dbpf.LRLE, wrong)


if __name__ == "__main__":
    unittest.main()
