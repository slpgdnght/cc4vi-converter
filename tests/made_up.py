"""Garments drawn by code and saved as real .package files: they test the whole reading path, and appear in the
screenshots, without anybody's custom content."""
import io
import pathlib
import struct
import sys
import zlib

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cc4vi.converter import dbpf, skeleton  # noqa: E402

BONES = ("Pelvis", "Spine0", "Spine2", "L_Thigh", "R_Thigh")
SKIRT = ((1.02, .125), (.97, .14), (.86, .185), (.70, .235), (.56, .28))
DRESS = ((1.38, .105), (1.28, .135), (1.16, .13), (1.05, .115), (.94, .15), (.78, .20), (.60, .25), (.45, .29))


def geom(profile, pleats=0, around=96, down=40):
    """A cloth of revolution. `profile`: (height, radius) from top to bottom, in metres."""
    heights, radii = np.array(profile).T
    t, angle = np.meshgrid(np.linspace(0, 1, down), np.linspace(0, 2 * np.pi, around + 1), indexing="ij")
    at = t * (len(heights) - 1)
    y = np.interp(at, range(len(heights)), heights)
    r = np.interp(at, range(len(heights)), radii) * (1 + .07 * t * np.cos(angle * pleats) * bool(pleats))
    place = np.stack([r * 1.12 * np.sin(angle), y, r * .85 * np.cos(angle)], -1)
    normal = np.cross(np.gradient(place, axis=1), np.gradient(place, axis=0))
    normal /= -np.linalg.norm(normal, axis=-1, keepdims=True)
    normal *= np.sign((normal * place * (1, 0, 1)).sum(-1, keepdims=True))
    uv = np.stack([angle / (2 * np.pi), t], -1)
    side = np.where(place[..., 0] > 0, 3, 4)
    joints = np.stack([np.where(y > 1.15, 2, np.where(y > 1.0, 1, 0)), side], -1)
    low = np.clip((.95 - y) / .4, 0, .8)
    weights = np.round(np.stack([1 - low, low], -1) * 255).astype("u1")
    points = np.zeros(t.size, [("p", "<f4", 3), ("n", "<f4", 3), ("uv", "<f4", 2), ("j", "u1", 4), ("w", "u1", 4)])
    points["p"], points["n"], points["uv"] = place.reshape(-1, 3), normal.reshape(-1, 3), uv.reshape(-1, 2)
    points["j"][:, :2], points["w"][:, :2] = joints.reshape(-1, 2), weights.reshape(-1, 2)
    a = (np.arange(down - 1)[:, None] * (around + 1) + np.arange(around)).ravel()
    b = a + around + 1
    faces = np.concatenate([np.stack([a, b, a + 1], 1), np.stack([a + 1, b, b + 1], 1)]).astype("<u2")
    fields = b"".join(struct.pack("<IIB", usage, 1, size) for usage, size in ((1, 12), (2, 12), (3, 8), (4, 4), (5, 4)))
    body = (struct.pack("<III", 0, 0, 0) + struct.pack("<II", len(points), 5) + fields + points.tobytes()
            + struct.pack("<IBI", 1, 2, faces.size) + faces.tobytes() + struct.pack("<III", 0, 0, 0)
            + struct.pack("<I", len(BONES)) + b"".join(struct.pack("<I", skeleton.fnv32(f"b__{b}__")) for b in BONES))
    # After the version come the offset of the keys, counted from its own end, and their size.
    return b"GEOM" + struct.pack("<III", 14, 4 + len(body), 0) + body


def cloth(kind, one, two, side=512):
    image = Image.new("RGBA", (side, side), one)
    draw, step = ImageDraw.Draw(image, "RGBA"), side // 8
    if kind == "stripes":
        for y in range(0, side, step):
            draw.rectangle((0, y, side, y + step // 3), fill=two)
    elif kind == "plaid":
        for at in range(0, side, step):
            draw.rectangle((at, 0, at + step // 3, side), fill=(*two, 130))
            draw.rectangle((0, at, side, at + step // 3), fill=(*two, 130))
    else:
        for y in range(0, side, step):
            for x in range(-step, side, step):
                x0 = x + (y // step % 2) * step // 2 + step // 4
                draw.ellipse((x0, y + step // 4, x0 + step // 3, y + step // 4 + step // 3), fill=two)
    out = io.BytesIO()
    image.save(out, "DDS", pixel_format="DXT5")
    return out.getvalue()


def record(title, body_type, mesh, texture, age_gender=0x2070):
    name = title.encode("utf-16-be")
    body = (bytes([len(name)]) + name + bytes(18) + struct.pack("<I", 1) + bytes(16) + struct.pack("<IHI", 1, 1, 2)
            + bytes(17) + struct.pack("<III", body_type, 0, age_gender) + bytes(16) + struct.pack("<BI", 1, 0xFF112233)
            + bytes(11) + bytes(72) + bytes(7) + struct.pack("<BBIBBB", 1, 0, 0, 0, 1, 1) + bytes([0, 2]) + bytes(14))
    keys = struct.pack("<BQIIQIIQII", 3, 0, 0, 0, mesh, 0, dbpf.GEOM, texture, 0, dbpf.DDS)
    return struct.pack("<III", 52, 4 + len(body), 0) + body + keys


def package(path, body_type, profile, kind, colours, pleats=0):
    """A .package with one garment and one variant per pair of colours."""
    first = zlib.crc32(path.stem.encode()) << 8
    resources = [((dbpf.GEOM, 0, first), geom(profile, pleats))]
    for number, (one, two) in enumerate(colours, 1):
        resources.append(((dbpf.DDS, 0, first + number), cloth(kind, one, two)))
        resources.append(((dbpf.CASP, 0, first + number), record(f"{path.stem}_{number}", body_type, first, first + number)))
    body, index = b"", struct.pack("<I", 0)
    for (rtype, group, instance), raw in resources:
        packed = zlib.compress(raw)
        index += struct.pack("<IIIIIIIHH", rtype, group, instance >> 32, instance & 0xFFFFFFFF, 96 + len(body),
                             len(packed) | 0x80000000, len(raw), 0x5A42, 1)
        body += packed
    header = bytearray(96)
    header[:4] = b"DBPF"
    for at, value in ((4, 2), (8, 1), (36, len(resources)), (44, len(index)), (64, 96 + len(body))):
        struct.pack_into("<I", header, at, value)
    path.write_bytes(bytes(header) + body + index)
    return path


def collection(folder):
    """The garments of the screenshots."""
    orange, pink, ink, cream, teal, sand = (240, 80, 40), (254, 118, 196), (28, 24, 30), (245, 236, 220), (30, 120, 125), (205, 170, 125)
    return [package(folder / "[CC4VI Demo] Plaid Pleated Skirt.package", 7, SKIRT, "plaid",
                    ((orange, ink), (teal, cream), (ink, pink), (cream, orange), (sand, ink), (pink, cream)), 16),
            package(folder / "[CC4VI Demo] Striped Summer Dress.package", 5, DRESS, "stripes",
                    ((cream, orange), (ink, cream), (pink, cream), (teal, sand)), 10),
            package(folder / "[CC4VI Demo] Polka Dot Skirt.package", 7, SKIRT, "dots",
                    ((ink, cream), (cream, ink), (pink, cream), (orange, cream), (teal, cream)))]
