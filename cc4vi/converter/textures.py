"""Turns The Sims 4 textures (RLE2, LRLE and DDS) into images.

RLE2 holds packed BC3 (DXT5) blocks; they are rebuilt here and decoded by Pillow.
LRLE holds the pixels themselves, with runs and a palette. Format as in LRLE.cs of TS4SimRipper
(cmarNYC and tau534).
"""
import io
import struct

import numpy as np
from PIL import Image

from cc4vi.converter import dbpf
from cc4vi.localization import Problem

EMPTY = bytes(8)
OPAQUE = b"\x00\x05" + b"\xff" * 6


def rle2_to_bc3(data):
    """(width, height, BC3 blocks) of the largest size."""
    if data[:8] != b"DXT5RLE2":
        raise Problem("error.unexpected", what="RLE2 texture header")
    width, height, mips = struct.unpack_from("<HHH", data, 8)
    # Each size: commands, then the streams of colour, colour indices,
    # alpha ends and alpha indices.
    command, *start = struct.unpack_from("<5i", data, 16)
    end = struct.unpack_from("<i", data, 36)[0] if mips > 1 else start[0]
    p0, p1, p2, p3 = start
    out = bytearray()
    for (value,) in struct.iter_unpack("<H", data[command:end]):
        kind, count = value & 3, value >> 2
        if kind == 0:
            out += (EMPTY + EMPTY) * count
        elif kind == 1:
            for _ in range(count):
                out += data[p2:p2 + 2] + data[p3:p3 + 6] + data[p0:p0 + 4] + data[p1:p1 + 4]
                p2, p3, p0, p1 = p2 + 2, p3 + 6, p0 + 4, p1 + 4
        elif kind == 2:
            for _ in range(count):
                out += OPAQUE + data[p0:p0 + 4] + data[p1:p1 + 4]
                p0, p1 = p0 + 4, p1 + 4
        else:
            raise Problem("error.unexpected", what="RLE2 texture data")
    if len(out) != ((width + 3) // 4) * ((height + 3) // 4) * 16:
        raise Problem("error.unexpected", what="RLE2 texture size")
    return width, height, bytes(out)


def _number(data, at, first, shift):
    """A number spread over 7-bit bytes. `first`: how many bits the code takes in the first one."""
    value = (data[at] & 0x7F) >> first
    while data[at] & 0x80:
        at += 1
        value += (data[at] & 0x7F) << shift
        shift += 7
    return value, at + 1


def _planes(data, at, count):
    """The four channels one by one, each with its own runs (first version only)."""
    out = bytearray()
    while len(out) < count * 4:
        code = data[at]
        copy = code & 1
        length = (code & 0x7F) >> (1 if copy else 2)
        if code & 0x80:
            at += 1
            length += data[at] << (6 if copy else 5)
        at += 1
        if copy:
            out += data[at:at + length]
            at += length
        elif code & 2:
            out += data[at:at + 1] * length
            at += 1
        else:
            out += bytes(length)
    if len(out) != count * 4:
        raise Problem("error.unexpected", what="LRLE texture data")
    return np.frombuffer(out, "u1").reshape(4, count).T.tobytes(), at


def _pixels_v1(data):
    out, at = [], 0
    while at < len(data):
        kind = data[at] & 3
        if kind in (1, 3):
            count, at = data[at] >> 2, at + 1
            if kind == 1:
                out.append(data[at:at + 4 * count])
                at += 4 * count
            else:
                block, at = _planes(data, at, count)
                out.append(block)
            continue
        count, at = _number(data, at, 2, 5)
        out.append(data[at:at + 4] * count if kind else bytes(4 * count))
        at += 4 if kind else 0
    return b"".join(out)


def _pixels_v2(data, palette):
    out, at = [], 0
    while at < len(data):
        code = data[at]
        if code & 1:
            count, at = _number(data, at, 2, 5)
            if code & 2:  # colours in a row
                out.append(data[at:at + 4 * count])
                at += 4 * count
            else:  # palette numbers
                for _ in range(count):
                    index, at = _number(data, at, 0, 7)
                    out.append(palette[index])
            continue
        if not code & 6:
            raise Problem("error.unexpected", what="LRLE texture data")
        count, at = _number(data, at, 3, 4)  # one repeated colour
        if code & 6 == 6:
            color, at = data[at:at + 4], at + 4
        elif code & 2:
            color, at = palette[data[at]], at + 1
        else:
            color, at = palette[data[at] | data[at + 1] << 8], at + 2
        out.append(color * count)
    return b"".join(out)


def lrle(data):
    """The image of an LRLE texture, at its largest size."""
    magic, version, width, height, mips = struct.unpack_from("<4s4sHHI", data)
    if magic != b"LRLE" or version not in (b"V002", bytes(4)) or not mips:
        raise Problem("error.unexpected", what="LRLE texture header")
    starts, at = struct.unpack_from(f"<{mips}I", data, 16), 16 + 4 * mips
    palette = []
    if version == b"V002":
        colors, = struct.unpack_from("<I", data, at)
        palette = [data[i:i + 4] for i in range(at + 4, at + 4 + 4 * colors, 4)]
        at += 4 + 4 * colors
    first = data[at:at + starts[1] - starts[0]] if mips > 1 else data[at:]
    try:
        pixels = _pixels_v2(first, palette) if version == b"V002" else _pixels_v1(first)
    except IndexError:
        raise Problem("error.unexpected", what="LRLE texture data") from None
    if width % 4 or height % 4 or len(pixels) != width * height * 4:
        raise Problem("error.unexpected", what="LRLE texture size")
    # They come in 4 x 4 tiles, with the channels as blue, green, red and alpha.
    blocks = np.frombuffer(pixels, "u1").reshape(height // 4, width // 4, 4, 4, 4)
    image = blocks.transpose(0, 2, 1, 3, 4).reshape(height, width, 4)
    return Image.fromarray(image[..., [2, 1, 0, 3]])


def decode(rtype, data):
    if rtype == dbpf.RLE2:
        width, height, blocks = rle2_to_bc3(data)
        return Image.frombytes("RGBA", (width, height), blocks, "bcn", 3)
    if rtype == dbpf.DDS:
        return Image.open(io.BytesIO(data)).convert("RGBA")
    if rtype == dbpf.LRLE:
        return lrle(data)
    raise Problem("error.unexpected", what=f"texture type {rtype:08X}")
