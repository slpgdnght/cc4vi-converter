"""Read-only reader for The Sims 4 .package files (DBPF 2.1)."""
import struct
import zlib
from typing import NamedTuple

from cc4vi.localization import Problem

CASP = 0x034AEECB  # CAS Part: the record of a garment, hairstyle, makeup, etc.
GEOM = 0x015A1849  # mesh with weights
RLE2 = 0x3453CF95  # compressed colour texture
LRLE = 0x2BC04EDF  # colour texture, newer format
DDS = 0x00B2D882


class Entry(NamedTuple):
    type: int
    group: int
    instance: int
    offset: int
    size: int
    mem_size: int


def read_index(f):
    """The entries of a .package opened in binary mode."""
    header = f.read(96)
    if len(header) < 96 or header[:4] != b"DBPF":
        raise Problem("error.not_package")
    if struct.unpack_from("<I", header, 4)[0] != 2:
        raise Problem("error.unexpected", what="DBPF version")
    count = struct.unpack_from("<I", header, 36)[0]
    if count == 0:
        return []
    position = struct.unpack_from("<I", header, 64)[0] or struct.unpack_from("<I", header, 40)[0]
    f.seek(position)
    data = f.read(struct.unpack_from("<I", header, 44)[0])

    pos = 0

    def u32():
        nonlocal pos
        value = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        return value

    flags = u32()
    # Bits 0-2: type, group and high instance shared by every entry.
    shared = [u32() if flags & (1 << i) else None for i in range(3)]
    entries = []
    for _ in range(count):
        rtype, group, high = [u32() if s is None else s for s in shared]
        low, offset, size, mem_size = u32(), u32(), u32(), u32()
        u32()  # compression type and an unused field
        entries.append(Entry(rtype, group, (high << 32) | low, offset, size & 0x7FFFFFFF, mem_size))
    return entries


def refpack(data):
    """Unpacks RefPack/QFS (an old format, rare in The Sims 4)."""
    big = data[0] & 0x80
    width = 4 if big else 3
    size = int.from_bytes(data[2:2 + width], "big")
    pos = 2 + width
    out = bytearray()
    while pos < len(data):
        b0 = data[pos]
        pos += 1
        if b0 < 0x80:
            b1 = data[pos]
            pos += 1
            plain, copy, back = b0 & 3, ((b0 >> 2) & 7) + 3, ((b0 & 0x60) << 3) + b1 + 1
        elif b0 < 0xC0:
            b1, b2 = data[pos], data[pos + 1]
            pos += 2
            plain, copy, back = b1 >> 6, (b0 & 0x3F) + 4, ((b1 & 0x3F) << 8) + b2 + 1
        elif b0 < 0xE0:
            b1, b2, b3 = data[pos:pos + 3]
            pos += 3
            plain = b0 & 3
            copy = ((b0 & 0x0C) << 6) + b3 + 5
            back = ((b0 & 0x10) << 12) + (b1 << 8) + b2 + 1
        elif b0 < 0xFC:
            plain, copy, back = ((b0 & 0x1F) << 2) + 4, 0, 0
        else:
            plain, copy, back = b0 & 3, 0, 0
        out += data[pos:pos + plain]
        pos += plain
        for _ in range(copy):
            out.append(out[-back])
        if b0 >= 0xFC:
            break
    if len(out) != size:
        raise Problem("error.unexpected", what="RefPack data")
    return bytes(out)


def read_resource(f, entry):
    f.seek(entry.offset)
    data = f.read(entry.size)
    if entry.size == entry.mem_size:
        return data
    if data[:1] == b"\x78":
        return zlib.decompress(data)
    if data[1:2] == b"\xfb":
        return refpack(data)
    raise Problem("error.unexpected", what="resource compression")
