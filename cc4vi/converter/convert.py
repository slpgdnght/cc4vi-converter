"""Converts the clothing of a .package to GLB: python -m cc4vi.converter.convert <file> [--variants 3|all]

The input file is never changed.
"""
import argparse
import pathlib
import re
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from cc4vi.converter import casp, dbpf, geom, glb, naming, preview, skeleton, textures
from cc4vi.localization import Problem

WORKERS = 4  # each process takes a few hundred MB


def merge(meshes):
    """Joins the meshes of a garment into one."""
    offsets = np.cumsum([0] + [len(m.position) for m in meshes[:-1]])
    join = lambda field: np.concatenate([getattr(m, field) for m in meshes])
    return (join("position"), join("normal"), join("uv"),
            np.concatenate([skeleton.weights(m) for m in meshes]),
            np.concatenate([m.faces + o for m, o in zip(meshes, offsets)]))


def visible_faces(uv, faces, image):
    """Drops the faces where the texture is transparent: The Sims shows the skin there."""
    alpha = np.asarray(image.getchannel("A"))
    height, width = alpha.shape
    corners = uv[faces]
    shares = [(i / 6, j / 6, (6 - i - j) / 6) for i in range(7) for j in range(7 - i)]
    keep = np.zeros(len(faces), bool)
    for share in shares:
        u, v = np.tensordot(share, corners, (0, 1)).T
        keep |= alpha[(v * height).astype(int) % height, (u * width).astype(int) % width] >= 128
    return faces[keep]


def compact(faces, *arrays):
    used, index = np.unique(faces, return_inverse=True)
    return index.reshape(-1, 3), *(a[used] for a in arrays)


def convert(source, output, limit, first=0, step=1, only=None, elsewhere={}, pictures=True):
    """Converts one of every `step` variants. Returns (number, report) of each one, and the total.

    `only`: records (resource numbers) of a single garment, in their order. `elsewhere`: which other
    file holds each missing mesh.
    """
    report = []
    with open(source, "rb") as f:
        entries = {(e.type, e.group, e.instance): e for e in dbpf.read_index(f)}

        def load(key):
            if key not in entries and key in elsewhere:
                with open(elsewhere[key], "rb") as other:
                    found = {(e.type, e.group, e.instance): e for e in dbpf.read_index(other)}
                    return dbpf.read_resource(other, found[key])
            if key not in entries:
                raise Problem("error.missing_resource", resource=f"{key[0]:08X}-{key[2]:016X}")
            return dbpf.read_resource(f, entries[key])

        parts = []
        for key in entries:
            if key[0] == dbpf.CASP:
                part = casp.parse(load(key))
                part = part._replace(body_type=naming.worn_on_top(part.body_type, part.name, source.stem))
                if casp.classify(part.body_type)[0] == "clothing" and part.age_gender & 0x70:
                    parts.append((key[2], part))
        if not parts:
            raise Problem("error.no_adult_clothing")
        # Always the same order, so that the numbers do not change between runs.
        parts.sort(key=lambda p: p[1].name)
        if only is not None:
            place = {instance: i for i, instance in enumerate(only)}
            parts = sorted((p for p in parts if p[0] in place), key=lambda p: place[p[0]])
            if len(parts) != len(only):
                raise Problem("error.file_changed")
        cache = {}
        for number, (instance, part) in list(enumerate(parts[:limit], 1))[first::step]:
            keys = tuple(part.lods[min(part.lods)]) if part.lods else ()
            if not keys or part.diffuse is None:
                raise Problem("error.no_mesh_or_texture", name=part.name)
            if keys not in cache:
                merged = merge([geom.parse(load(k)) for k in keys])
                # With the skin included: its weights help to place the joints.
                cache[keys] = *merged, skeleton.estimate(merged[0], merged[3])
            position, normal, uv, weight, faces, joints = cache[keys]
            image = textures.decode(part.diffuse[0], load(part.diffuse))
            kept = visible_faces(uv, faces, image)
            if not len(kept):
                raise Problem("error.transparent")
            kept, *arrays, weight = compact(kept, position, normal, uv, weight)
            cuff = 0
            if joints:
                joints, cuff = skeleton.cuffs_at_wrist(joints, arrays[0])
            skin = joints and (*joints, weight[:, [skeleton.NAMES.index(n) for n in joints[0]]])
            name = f"variant_{number:02d}"
            output.mkdir(parents=True, exist_ok=True)
            glb.write(output / f"{name}.glb", part.name, *arrays, kept, image, {
                "category": casp.classify(part.body_type)[1],
                "gender": casp.genders(part.age_gender),
                "sims_id": f"{instance:016X}", "source": source.name,
                **({"skeleton": "estimated positions"} if skin else {}),
                **({"hand_moved_m": round(float(cuff), 3)} if cuff else {})}, skin)
            if pictures:
                preview.render(*arrays, kept, image).save(output / f"{name}.png")
            report.append((number, f"{name}: {len(kept)} triangles ({len(faces) - len(kept)} of skin "
                                   f"removed), texture {image.width}x{image.height}"))
    return report, len(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path, default=pathlib.Path("output"))
    parser.add_argument("--variants", default="1", help="how many colour variants, or 'all'")
    args = parser.parse_args()
    if not args.source.is_file():
        sys.exit(f"Not found: {args.source}")
    limit = None if args.variants == "all" else int(args.variants)
    folder = args.output / re.sub(r"[^\w\- ]+", "", args.source.stem).strip()
    try:
        workers = WORKERS if limit is None else min(WORKERS, max(limit, 1))
        with ProcessPoolExecutor(workers) as pool:
            jobs = [pool.submit(convert, args.source, folder, limit, i, workers)
                    for i in range(workers)]
            results = [job.result() for job in jobs]
        report = [line for _, line in sorted(sum((r[0] for r in results), []))]
        total = results[0][1]
    except ValueError as error:
        sys.exit(f"Error: {error}")
    print(*report, sep="\n")
    print(f"{len(report)} of {total} variants in {folder.resolve()}")


if __name__ == "__main__":
    main()
