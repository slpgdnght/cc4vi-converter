"""Reads a GEOM mesh from The Sims 4.

Format as in GEOM.cs of TS4SimRipper (cmarNYC) and blender-sims4-geom (SmugTomato,
blancodagoat), both GPL-3.0.
"""
import struct
from typing import NamedTuple

import numpy as np

from cc4vi.localization import Problem

POSITION, NORMAL, UV, JOINTS, WEIGHTS = 1, 2, 3, 4, 5


class Mesh(NamedTuple):
    position: np.ndarray  # metres, Y up, facing +Z
    normal: np.ndarray
    uv: np.ndarray        # origin at the top left
    joints: np.ndarray    # indices into bones
    weights: np.ndarray
    faces: np.ndarray
    bones: tuple          # FNV-32 hash of each bone's name


def parse(data):
    pos = data.find(b"GEOM")
    if pos < 0:
        raise Problem("error.unexpected", what="mesh without a GEOM block")
    pos += 4

    def u32():
        nonlocal pos
        value = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        return value

    version = u32()
    if not 12 <= version <= 15:
        raise Problem("error.unexpected", what=f"mesh version {version}")
    tgi_offset = u32()
    tgi_position = pos + tgi_offset
    u32()
    if u32():  # material: the one in the garment's record is used
        size = u32()
        pos += size
    pos += 8
    count = u32()

    fields, seen = [], {}
    for _ in range(u32()):
        usage, _, size = struct.unpack_from("<IIB", data, pos)
        pos += 9
        repeat = seen.get(usage, 0)
        seen[usage] = repeat + 1
        kind = {POSITION: "<f4", NORMAL: "<f4", UV: "<f4", JOINTS: "u1", WEIGHTS: "u1"}.get(usage, "u1")
        fields.append((f"{usage}_{repeat}", kind, (size // np.dtype(kind).itemsize,)))
    vertices = np.frombuffer(data, np.dtype(fields), count, pos)
    pos += vertices.nbytes
    for usage in (POSITION, NORMAL, UV, JOINTS, WEIGHTS):
        if usage not in seen:
            raise Problem("error.unexpected", what=f"mesh without field {usage}")

    if u32() != 1:
        raise Problem("error.unexpected", what="mesh with several face groups")
    size = data[pos]
    pos += 1
    amount = u32()
    faces = np.frombuffer(data, {2: "<u2", 4: "<u4"}[size], amount, pos).reshape(-1, 3)
    pos += faces.nbytes

    for _ in range(u32()):  # UV seams
        pos += 4
        amount = u32()
        pos += amount * 8
    if version >= 13:
        amount = u32()
        pos += amount * 6
    amount = u32()
    pos += amount * (66 if version >= 14 else 63)
    bones = struct.unpack_from(f"<{u32()}I", data, pos)
    pos += 4 * len(bones)
    if version >= 15 and u32():
        raise Problem("error.unexpected", what="mesh with geometry states")
    # Check: with any size wrong, reading would not end exactly here.
    if pos != tgi_position:
        raise Problem("error.unexpected", what=f"mesh structure ({pos} instead of {tgi_position})")

    joints, weights = vertices["4_0"], vertices["5_0"] / 255.0
    if faces.size and faces.max() >= count or (joints[weights > 0] >= len(bones)).any():
        raise Problem("error.unexpected", what="mesh index out of range")
    return Mesh(vertices["1_0"], vertices["2_0"], vertices["3_0"], joints, weights,
                faces.astype(np.uint32), bones)
