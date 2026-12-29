"""Fits a GLB to the body of Jason or Lucia: python -m cc4vi.converter.fitting <garment.glb> [--body jason]

Uses Modmee's converter (GPL-3.0) as a separate program, pinned to one version: its command line
is internal and may change. Installs nothing in the game. Without the reference files
(folder `reference`), the body is approximate.
"""
import argparse
import hashlib
import json
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import zlib
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple

import numpy as np
from PIL import Image

from cc4vi import paths
from cc4vi.converter import atlas, glb, preview
from cc4vi.localization import Problem

TOOL = paths.MODMEE
PLUGINS = paths.REFERENCE / "plugins"  # files of the user's game, not to be shared
TOOL_SHA256 = "5ca2fe3eec7fd3c58a92bab63896058caa9ebcb09b21711b7c427c9af4a915b7"
BODIES = {"jason": 1, "lucia": 2}
KINDS = ("top", "full", "bottom", "shoes")  # clothing only
SIDE = 2048


class Fitted(NamedTuple):
    position: np.ndarray  # metres, Y up, facing +Z
    normal: np.ndarray
    uv: np.ndarray
    faces: np.ndarray
    body: tuple           # points and faces of the body used
    real_body: bool
    bone: np.ndarray      # joaat of the bones each point follows, and how much
    weight: np.ndarray


def run(command, job, plugins, *more):
    done = subprocess.run([str(TOOL), command, "--job", str(job), "--plugins", str(plugins), *more],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=300, creationflags=subprocess.CREATE_NO_WINDOW)
    last = (done.stdout.strip().splitlines() or [""])[-1]
    if done.returncode or not last.startswith("OK "):
        raise Problem("error.modmee", command=command, said=str(last or done.stderr.strip() or done.returncode))
    return last


def y_up(points):
    return np.stack([points[:, 0], points[:, 2], -points[:, 1]], -1)


def split_fit(data):
    """The parts of fit.mgf (gs_fitfile.hpp of Modmee 0.43.8): header, points, faces, regions and body."""
    if data[:4] != b"MGF1" or zlib.crc32(data[:-4]) != struct.unpack("<I", data[-4:])[0]:
        raise Problem("error.unexpected", what="Modmee result")
    version, _, _, flags, points, triangles, regions, body_points, body_triangles = \
        struct.unpack_from("<9I", data, 4)
    joints = 8 if version > 1 else 4
    vertex = np.dtype([("position", "<f4", 3), ("normal", "<f4", 3), ("uv", "<f4", 2),
                       ("region", "u1"), ("weld", "<u4"),
                       ("joint", "<u4", joints), ("weight", "<f4", joints)])
    parts, at = [], 40 + 13 * 4
    for kind, count in ((vertex, points), ("<u4", triangles * 3), ("u1", regions * 10),
                        ("<f4", body_points * 3), ("<u4", body_triangles * 3)):
        parts.append(np.frombuffer(data, kind, count, at))
        at += parts[-1].nbytes
    if at != len(data) - 4:
        raise Problem("error.unexpected", what="Modmee result size")
    return data[:40 + 13 * 4], *parts


def join_fit(head, vertices, faces, regions, body_points, body_triangles):
    """Writes fit.mgf again with other points or fewer faces."""
    head = bytearray(head)
    struct.pack_into("<2I", head, 20, len(vertices), faces.size // 3)
    data = bytes(head) + b"".join(part.tobytes() for part in (vertices, faces, regions, body_points, body_triangles))
    return data + struct.pack("<I", zlib.crc32(data))


def read_fit(data):
    head, vertices, faces, _, body_points, body_triangles = split_fit(data)
    return Fitted(y_up(vertices["position"]), y_up(vertices["normal"]), vertices["uv"], faces.reshape(-1, 3),
                  (y_up(body_points.reshape(-1, 3)), body_triangles.reshape(-1, 3)),
                  bool(struct.unpack_from("<I", head, 16)[0] & 2), vertices["joint"], vertices["weight"])


def read_picture(data):
    """Reads the garment's texture from picture.ttpf (gs_pool.hpp of Modmee 0.43.8)."""
    spans, pages = (16, 32, 128, 512), 688
    if data[:4] != b"RDS5" or data[256:260] != b"ETPF":
        raise Problem("error.unexpected", what="Modmee texture header")
    rows = struct.unpack_from("<21Q", data, 24)
    pictures = []
    for picture in range(5):
        raw = b""
        for part in range(4):
            row, following = rows[picture * 4 + part:picture * 4 + part + 2]
            raw += zlib.decompress(data[(row & 0x3FFFFFF) * 256:(following & 0x3FFFFFF) * 256])
        if len(raw) != pages * 4096:
            raise Problem("error.unexpected", what="Modmee texture data")
        pictures.append(np.frombuffer(raw, "<u8")[720896 // 8:])
    # The other four are plain grey: ours is the one with the most distinct blocks.
    blocks = max(pictures, key=lambda p: len(np.unique(p)))
    bits = (1, -1, 2, 3, -2, -3, 4, -4, 5, -5, 6, -6, 7)  # column (+) or row (-)
    y, x = np.mgrid[0:SIDE // 4, 0:SIDE // 4]
    place = (y // 64 * (SIDE // 4 // 128) + x // 128) * 8192
    for bit, source in enumerate(bits):
        line = x % 128 if source > 0 else y % 64
        place |= (line >> (abs(source) - 1) & 1) << bit
    return Image.frombytes("RGBA", (SIDE, SIDE), blocks[place].tobytes(), "bcn", 1)


def clear_waist(position, gap=0.03):
    """Moves the centre of the front hem out by `gap` metres: the button and fly of the trousers show there.

    Modmee's `over` option loosens the whole garment and makes the character look wider.
    """
    x, y, z = position.T
    hem = y[np.abs(x) < 0.15].min(initial=y.min())
    up = np.clip((0.24 - (y - hem)) / 0.11, 0, 1)  # in full up to 13 cm from the hem, nothing at 24
    near = np.exp(-(x / 0.12) ** 4) * up * up * (3 - 2 * up)
    front = np.clip(z / 0.05, 0, 1)
    return position + np.outer(gap * near * front, (0, 0, 1))


def unstick(position, normal, gap=0.001):
    """Separates two-sided cloth: points in the same place that face opposite ways.

    Modmee merges them when it recomputes the normals, and the cloth comes out with dark spots.
    """
    _, spot = np.unique(np.round(position * 1e5).astype(int), axis=0, return_inverse=True)
    spot = spot.ravel()
    total, count = np.zeros((spot.max() + 1, 3)), np.bincount(spot)
    np.add.at(total, spot, normal)
    # At a seam or an edge the normals nearly agree; on two sides they cancel out.
    folded = np.linalg.norm(total, axis=1) / count < 0.5
    return position + gap * normal * folded[spot, None]


def plain(uv, faces, image):
    """The same texture in a single colour."""
    color = image.convert("RGB").resize((1, 1), Image.BOX).getpixel((0, 0))
    return uv, Image.new("RGB", image.size, color)


class Adjust(NamedTuple):
    """Corrections by hand, within Modmee's limits (gs_plan.hpp). Metres and degrees."""
    size: float = 1.0
    width: float = 1.0
    depth: float = 1.0
    length: float = 1.0
    side: float = 0.0    # + towards the wearer's left
    front: float = 0.0   # + forwards
    up: float = 0.0
    turn: float = 0.0
    tilt: float = 0.0
    lean: float = 0.0
    waist: float = 0.03  # gap of the front hem (upper body only)
    room: int = 0        # millimetres of slack over the body; widens the garment

    def plan(self):
        lines = [f"size {self.size:.4f}", f"width {self.width:.4f}", f"depth {self.depth:.4f}",
                 f"length {self.length:.4f}", f"offset {self.side:.4f} {-self.front:.4f} {self.up:.4f}",
                 f"turn {self.turn:.2f} {self.tilt:.2f} {self.lean:.2f}"]
        return lines + ([f"over {self.room}"] if self.room else [])


def run_fit(data, job, body, kind, label, plugins, adjust=Adjust()):
    job.mkdir(parents=True, exist_ok=True)
    source = job / "garment.glb"
    source.write_bytes(data)
    (job / "source.txt").write_text(str(source), encoding="utf-8")
    run("inspect", job, plugins)
    parts = [line.split()[1] for line in
             (job / "inspect.txt").read_text(encoding="utf-8").splitlines()
             if line.startswith("part ")]
    (job / "plan.txt").write_text("\n".join([
        "Modmee garment plan 1", f"source {source}",
        f"source_sha256 {hashlib.sha256(data).hexdigest()}", f"source_size {len(data)}",
        f"sex {BODIES[body]}", f"kind {kind}", f"parts {','.join(parts)}", "colours 1",
        *adjust.plan(), f"label {label}", "end", ""]), encoding="utf-8", newline="\n")
    run("fit", job, plugins)
    if not (job / "picture.ttpf").is_file():
        raise Problem("error.modmee_picture")


def picture_line(job):
    line, = (x for x in (job / "fit.txt").read_text(encoding="utf-8").splitlines()
             if x.startswith("picture "))
    return line


def check_tool():
    if not TOOL.is_file():
        raise Problem("error.tool_missing", tool="Modmee 0.43.8")
    if hashlib.sha256(TOOL.read_bytes()).hexdigest() != TOOL_SHA256:
        raise Problem("error.tool_changed", tool="Modmee 0.43.8")


def same_layout(before, after):
    """Are the points still in their place of the print? Modmee adds some when smoothing, slightly off at times."""
    old, new = (np.unique(np.round(uv * 1000).astype(int) @ (1, 1 << 20)) for uv in (before, after))
    return np.isin(old, new).mean() > 0.5


def shape(source, job, body, kind, label, adjust=Adjust(), plugins=PLUGINS):
    """The shape only, with the print laid out apart: returns (garment, image, notes).

    This is what the wardrobe uses, which brings its own print. Takes half as long as `fit`.
    """
    check_tool()
    picture = []

    def paint(uv, faces, image):
        uv, image = atlas.repack(uv, faces, image)
        picture.append(atlas.square(image))
        return plain(uv, faces, image)

    raw = source.read_bytes()
    normal = glb.read(raw)[1]

    def move(position):
        position = unstick(position, normal)
        return clear_waist(position, adjust.waist) if kind == "top" and adjust.waist else position

    data = glb.rework(raw, paint, move)
    run_fit(data, job.resolve(), body, kind, label, plugins.resolve(), adjust)
    fitted = read_fit((job / "fit.mgf").read_bytes())
    before = []
    glb.rework(data, lambda uv, faces, image: (before.append(uv) or uv, image))
    if not same_layout(before[0], fitted.uv):
        raise Problem("error.layout_moved")
    text = (job / "fit.txt").read_text(encoding="utf-8")
    return fitted, picture[0], [line[5:] for line in text.splitlines() if line.startswith("note ")]


def fit(source, job, body="jason", kind="top", label=None, plugins=PLUGINS, like=None):
    """Fits the garment and leaves the result in `job`. Returns (garment, image, notes).

    `plugins` is a folder of this project, not the game's. With the reference files inside, the
    real body is used; without them, an approximate one.

    `like` is the GLB of another variant of the garment: its texture layout is used.

    Modmee splits triangles where the colour changes and dents the cloth around the print.
    So the shape is fitted with a plain texture and the image comes from a second fit.
    """
    check_tool()
    label, job, plugins = label or source.stem, job.resolve(), plugins.resolve()
    plugins.mkdir(parents=True, exist_ok=True)
    # The original does not change: the work is done on copies inside `job`.
    model = glb.picture(like.read_bytes()) if like else None
    painted = glb.rework(source.read_bytes(), lambda *x: atlas.repack(*x, model),
                         clear_waist if kind == "top" else None)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda x: run_fit(*x, body, kind, label, plugins),
                      ((glb.rework(painted, plain), job), (painted, job / "print"))))
    fitted = read_fit((job / "fit.mgf").read_bytes())
    other = read_fit((job / "print/fit.mgf").read_bytes()).uv
    if max(np.abs(fitted.uv.min(0) - other.min(0)).max(),
           np.abs(fitted.uv.max(0) - other.max(0)).max()) > 1e-3:
        raise Problem("error.layout_moved")
    text = (job / "fit.txt").read_text(encoding="utf-8")
    (job / "fit.txt").write_text(text.replace(picture_line(job), picture_line(job / "print")),
                                 encoding="utf-8", newline="\n")
    shutil.copyfile(job / "print/picture.ttpf", job / "picture.ttpf")
    notes = [line[5:] for line in text.splitlines() if line.startswith("note ")]
    return fitted, read_picture((job / "picture.ttpf").read_bytes()), notes


# Material values that are changed: field -> (as Modmee leaves it, as cloth has it).
# Measured on 134 fabrics of the game. Modmee starts from a life vest, which is shiny.
SURFACE = {0xA98E2243: (0.15, 1.0),  # specularcolor
           0xBCDFE0E9: (1.0, 0.2)}   # no known name; only the vest has 1
# Gloss maps of the vest -> those of a cotton T-shirt of the game. On the way to the wardrobe they become
# those of wardrobe.MATTE: these belong to another kind of mesh and make the cloth shine here.
COTTON = {0x3302A5FFC84D04BA: 0xF15BEF3D0443D937, 0x3C69E0F6AF840677: 0xC5E70C76E5E61A03}


def matte(entry):
    """Gives the garment the material of cloth instead of that of a life vest.

    The place of the fields is that of gs_material.hpp of Modmee 0.43.8.
    """
    def place(data, field, name):
        key = struct.pack("<I", field)
        if data.count(key, 0, 4096) != 1:
            raise Problem("error.unexpected", what=f"material of {name}")
        form, = struct.unpack_from("<I", data, data.index(key) + 4)
        return form >> 8 & 0x3FFF

    for folder in {p.parent for p in entry.glob("additem-*/picture.ttpf")}:
        manifest = folder / "manifest.txt"
        before = manifest.read_bytes()
        text = before.decode("utf-8")
        for file, facts in json.loads(text).items():
            path = folder / f"{file}.zdd"
            data = bytearray(path.read_bytes())
            # The weave Modmee turns off (0, 0, 28, 28) tells where the values begin.
            weave = data.find(struct.pack("<4f", 0, 0, 28, 28), 0, 4096)
            start = weave - place(data, 0x6022028B, path.name)
            for field, (old, new) in SURFACE.items():
                at = start + place(data, field, path.name)
                if weave < 0 or data[at:at + 4] != struct.pack("<f", old):
                    raise Problem("error.unexpected", what=f"material value of {path.name}")
                data[at:at + 4] = struct.pack("<f", new)
            for old, new in COTTON.items():
                key = struct.pack("<Q", old)
                if data.count(key) != 1:
                    raise Problem("error.unexpected", what=f"gloss map of {path.name}")
                data[data.index(key):data.index(key) + 8] = struct.pack("<Q", new)
            path.write_bytes(data)
            text = text.replace(facts["sha256"], hashlib.sha256(data).hexdigest())
        manifest.write_bytes(text.encode("utf-8"))
        record = entry / "entry.txt"
        record.write_bytes(record.read_bytes().replace(
            hashlib.sha256(before).hexdigest().encode(),
            hashlib.sha256(manifest.read_bytes()).hexdigest().encode()))


def plan_hash(text):
    return hashlib.sha256(text).hexdigest().encode()


def shape_key(text):
    """Modmee's `shape_key` (gs_plan.hpp): the hash of the plan without its colours and with an empty label."""
    return plan_hash(re.sub(rb"(?m)^label .*$", b"label Garment", re.sub(rb"(?m)^region .*\n", b"", text)))


def point_to_source(job):
    """Modmee keeps absolute paths in the job: they are corrected if the project folder has moved."""
    source = job / "garment.glb"
    plan, text = job / "plan.txt", (job / "plan.txt").read_bytes()
    found = re.search(rb"(?m)^source (.+)$", text)
    if found[1].decode("utf-8") == str(source):
        return
    new = text[:found.start(1)] + str(source).encode("utf-8") + text[found.end(1):]
    facts = job / "fit.txt"
    said = facts.read_bytes()
    for of in (plan_hash, shape_key):
        said = said.replace(of(text), of(new))
    facts.write_bytes(said)
    plan.write_bytes(new)
    (job / "source.txt").write_text(str(source), encoding="utf-8")


def save(job, plugins=PLUGINS, replace=False):
    """Saves the fit in `job` as a garment for the game and returns its folder.

    It stays in the project's own library: nothing is installed here. With `replace`, if the garment was
    already there, Modmee sends the old one to its bin (`modmee_garments/trash`).
    """
    point_to_source(job.resolve())
    _, _, name, kit, *why = run("save", job.resolve(), plugins.resolve(), *(() if replace else ("--fresh", "yes"))).split(" ", 4)
    if kit != "kit":
        raise Problem("error.modmee", command="save", said=" ".join(why))
    entry, = (plugins / "modmee_garments/library").glob(f"*/{name}")
    matte(entry)
    for manifest in entry.glob("additem-*/manifest.txt"):
        for file, facts in json.loads(manifest.read_text(encoding="utf-8")).items():
            data = (manifest.parent / f"{file}.zdd").read_bytes()
            if hashlib.sha256(data).hexdigest() != facts["sha256"]:
                raise Problem("error.unexpected", what=f"saved model {file}.zdd")
    return entry


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=pathlib.Path)
    parser.add_argument("--body", choices=BODIES, default="jason")
    parser.add_argument("--kind", choices=KINDS, default="top")
    parser.add_argument("--name", help="name of the garment in Modmee")
    parser.add_argument("--save", action="store_true", help="creates the garment for the game")
    args = parser.parse_args()
    if not args.source.is_file():
        sys.exit(f"Not found: {args.source}")
    job = args.source.parent / args.body / args.source.stem
    try:
        fitted, image, notes = fit(args.source, job, args.body, args.kind, args.name)
        entry = save(job) if args.save else None
    except (ValueError, subprocess.TimeoutExpired) as error:
        sys.exit(f"Error: {error}")
    preview.render(fitted.position, fitted.normal, fitted.uv, fitted.faces, image, 900,
                 fitted.body).save(job / "preview.png")
    print(f"{len(fitted.faces)} triangles, body "
          + ("of the game" if fitted.real_body else "approximate"))
    print(*(f"- {note}" for note in notes), sep="\n")
    print(entry or job)


if __name__ == "__main__":
    main()
