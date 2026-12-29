"""Reads from a CAS Part what is needed to know whether it is clothing.

Field order as in CASP.cs of TS4SimRipper, by cmarNYC (GPL-3.0):
github.com/CmarNYC-Tools/TS4SimRipper
"""
import io
import struct
from typing import NamedTuple

from cc4vi.localization import Problem

# Clothing only. Gloves, jewellery, glasses, hats, hair, makeup, etc. are left out.
CLOTHING = {
    5: "full body",
    6: "upper body",
    7: "lower body",
    8: "shoes",
    0x24: "socks",
    0x2A: "tights",
}
LAST_KNOWN_BODY_TYPE = 0x49


class CasPart(NamedTuple):
    version: int
    name: str
    body_type: int
    age_gender: int
    colors: tuple      # ARGB swatches
    lods: dict         # level of detail -> keys (type, group, instance) of its meshes
    diffuse: tuple     # key of the colour texture, or None
    tags: frozenset = frozenset()  # tags of the Sims catalogue


def parse(data):
    s = io.BytesIO(data)

    def raw(size):
        chunk = s.read(size)
        if len(chunk) != size:
            raise Problem("error.unexpected", what="CAS Part cut short")
        return chunk

    def read(fmt):
        return struct.unpack(fmt, raw(struct.calcsize(fmt)))[0]

    version = read("<I")
    tgi_offset = read("<I")
    if read("<I") != 0:
        raise Problem("error.unexpected", what="CAS Part with presets")

    # Name: length in bytes (7 bits per byte), then UTF-16 big endian.
    length, shift = 0, 0
    while True:
        byte = read("<B")
        length |= (byte & 0x7F) << shift
        if not byte & 0x80:
            break
        shift += 7
    name = raw(length).decode("utf-16-be")

    raw(4 + 2 + 4 + 4 + 1)  # priority, order, outfit, material, options
    if version >= 39:
        raw(1)
    if version >= 50:
        raw(2)
    if version >= 51:
        raw(8 * read("<I"))
    else:
        raw(16 if version >= 41 else 8)
    raw(8 if version > 36 else 4)
    shape = "<HI" if version >= 37 else "<HH"  # tags: group and value
    tags = frozenset(value for _, value in struct.iter_unpack(shape, raw(read("<I") * struct.calcsize(shape))))
    raw(12 + (4 if version >= 43 else 0) + 1)  # price, texts, texture space
    body_type = read("<I")
    raw(4)  # subtype
    age_gender = read("<I")
    if version >= 32:
        raw(4)  # species
    if version >= 34:
        raw(12)
    elif read("<B"):
        raw(1)
    colors = tuple(read("<I") for _ in range(read("<B")))
    raw(2)
    if version >= 28:
        raw(8)
    if version >= 30 and read("<B"):
        raw(12)
    raw((4 if version >= 31 else 0) + (8 if version >= 46 else 0)
        + (8 if version >= 38 else 0) + (8 if version >= 39 else 0)
        + (44 if version >= 44 else 0))
    if version >= 46:
        raw(read("<B"))
    raw(6)
    lods = {}
    for _ in range(read("<B")):
        level = read("<B")
        raw(4)
        raw(12 * read("<B"))
        lods.setdefault(level, []).extend(raw(read("<B")))
    raw(read("<B"))
    diffuse = read("<B")

    # The key table is at the end; its offset counts from byte 8.
    s.seek(tgi_offset + 8)
    keys = []
    for _ in range(read("<B")):
        instance, group, rtype = struct.unpack("<QII", raw(16))
        keys.append((rtype, group, instance))
    if s.read(1):
        raise Problem("error.unexpected", what="CAS Part version")

    def key(index):
        if index >= len(keys):
            raise Problem("error.unexpected", what="CAS Part reference out of range")
        return keys[index]

    texture = key(diffuse)
    return CasPart(version, name, body_type, age_gender, colors,
                   {n: [key(i) for i in ids] for n, ids in lods.items()},
                   texture if texture[2] else None, tags)


def classify(body_type):
    """(state, what it is). State: clothing, excluded or unknown."""
    if body_type in CLOTHING:
        return "clothing", CLOTHING[body_type]
    if 0 < body_type <= LAST_KNOWN_BODY_TYPE:
        return "excluded", Problem("skipped.not_clothing", kind=body_type)
    return "unknown", Problem("skipped.unknown", kind=body_type)


def genders(age_gender):
    found = [n for bit, n in ((0x1000, "male"), (0x2000, "female")) if age_gender & bit]
    return "/".join(found) or "not stated"


def ages(age_gender):
    names = ("baby", "toddler", "child", "teen", "young adult", "adult", "elder")
    return "/".join(n for i, n in enumerate(names) if age_gender & (1 << i)) or "not stated"
