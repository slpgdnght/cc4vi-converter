"""The real body of Jason and Lucia for the viewer, with approximate weight and muscle.

  python -m cc4vi.converter.bodies <game folder>     extracts both bodies with vicerpf (the game is only read)

The game changes the physique by moving dozens of muscle bones (BM_L_Bicep, MH_L_Butt...). Those bones and their
weights are the game's own. How far each one moves with each control is not documented, so the amounts here are an
approximation to check clearances: they do not reach the game and do not change the garment.
"""
import functools
import json
import pathlib
import re
import struct
import subprocess
import sys
import tempfile
from typing import NamedTuple

import numpy as np

from cc4vi import paths
from cc4vi.localization import Problem

TOOL = paths.VICERPF
BODIES = paths.REFERENCE / "bodies"
# Archive and entry of each piece: entries go by the name64 of their name, which is what a listing shows.
SKELETONS = "7966580c5fe53cbd"  # metaped_fragments
PARTS = {"jason": ("64c136f030398043", (("349c9e7328f87e97", "83f1857f417c05d6"),    # hand_mr1_000_nude_cull+hi
                                        ("747296615aa5be9d", "4addfa36936b157d"),    # feet_mr1_000_nude_cull+hi
                                        ("cd7a054a02ce9125", "497da17d410a16bc"))),  # player_story000_01_head…+hi
         "lucia": ("c9888b65009b33b7", (("349c9e7328f87e97", "ff9e0e2692adb113"),
                                        ("747296615aa5be9d", "748db300015aa1e2"),
                                        ("cd7a054a02ce9125", "1855f97dec865ca4")))}

# Zone -> (stretch of the body, how much it grows at most, bones and their share). S is the side.
ZONES = {
    "weight": {
        "waist": ("trunk", 0.30, "BM_Stomach 1 BM_StomachUpper .7 BM_Stomach_S_low 1 BM_Stomach_low 1 BM_S_Spine0 .9 "
                    "BM_S_Spine1 .9 BM_S_Spine2 .8 MH_S_HipFront 1 MH_S_HipSide .9 BM_S_RearSpine0 .6 BM_RearSpine1 .4 "
                    "BM_RearSpine2 .4 BM_pelvisFront .6 BM_Spine0 .8 MH_S_Hip .9"),
        "hips": ("trunk", 0.20, "BM_S_Pelvis 1 BM_pelvisRear .9 BM_pelvisRearLo 1 MH_S_Butt 1 BM_pelvisFront .4 BM_S_Thigh .4"),
        "torso": ("trunk", 0.18, "BM_S_Pectoralis .8 BM_S_PectoralisLo 1 SEC_S_Full_Breast 1 SEC_S_Mid_Breast 1 "
                            "BM_S_Bot_Breast 1 BM_Cleavage .6 BM_S_Spine3 .9 BM_S_Spine4 .9 BM_Spine5 .6 BM_RearSpine3 .6 "
                            "BM_RearSpine4 .6 BM_RearSpine5 .5 MH_RibLo .8 MH_S_Latissimus .8 MH_S_ArmPit .6 MH_S_Teres .6"),
        "arms": ("arm", 0.28, "BM_S_UpperArm .9 BM_S_UpperArmLo .8 BM_S_Bicep 1 BM_S_Tricep 1 MH_S_Bicep 1 MH_S_TricepLower .9 "
                   "BM_S_Forearm .6 BM_S_Brachioradialis .6 MH_S_ElbowUpper .6 MH_S_ElbowCrease .5 MH_S_ElbowLower .5 "
                   "RB_S_Wrist03 .4 RB_S_Wrist02 .2"),
        "legs": ("leg", 0.24, "BM_S_Thigh .9 BM_S_ThighInner 1 MH_S_Thigh 1 RB_S_Thigh02 1 RB_S_Thigh03 .8 BM_S_Quadriceps .8 "
                    "BM_S_Hamstrings .8 MH_S_Knee .4 MH_S_KneeCrease .5 BM_S_Calf .6 MH_S_Calf .7")},
    "muscle": {
        "shoulders": ("shoulder", 0.24, "BM_S_DeltoidMid 1 BM_S_DeltoidFront 1 BM_S_DeltoidBack 1 BM_S_DeltoidDefinition 1 "
                    "MH_S_HumerusHead 1 BM_S_Scapula .8 BM_S_Trapezius .5 BM_S_UpperArm .5"),
        "torso": ("trunk", 0.14, "BM_S_Pectoralis 1 BM_S_PectoralisLo 1 MH_S_Latissimus 1 MH_S_Teres 1 BM_S_Spine4 .7 "
                            "BM_S_Spine3 .5 BM_RearSpine4 .7 BM_RearSpine5 .7 BM_Spine5 .5 MH_S_ArmPit .7 SEC_S_Full_Breast .5"),
        "abdomen": ("trunk", 0.06, "BM_Stomach 1 BM_StomachUpper 1 BM_S_Spine2 .6 BM_S_Spine1 .4"),
        "arms": ("arm", 0.30, "BM_S_Bicep 1 BM_S_Tricep 1 MH_S_Bicep 1 BM_S_UpperArm .8 BM_S_UpperArmLo .5 MH_S_TricepLower .7 "
                   "BM_S_Brachioradialis 1 BM_S_Forearm .7 RB_S_Wrist03 .4"),
        "glutes": ("leg", 0.14, "MH_S_Butt 1 BM_pelvisRearLo .5"),
        "legs": ("leg", 0.20, "BM_S_Quadriceps 1 BM_S_Hamstrings 1 RB_S_Thigh02 1 RB_S_Thigh03 .9 BM_S_Thigh .7 "
                    "BM_S_ThighInner .7 BM_S_Calf .8 MH_S_Calf 1")}}
LINES = {"arm": ("SKEL_{}_UpperArm", "SKEL_{}_Forearm", "SKEL_{}_Hand"),
         "leg": ("SKEL_{}_Thigh", "SKEL_{}_Calf", "SKEL_{}_Foot"),
         "shoulder": ("SKEL_{}_UpperArm", "SKEL_{}_Forearm")}
SPINE = ("SKEL_Pelvis", "SKEL_Spine1", "SKEL_Spine3", "SKEL_Neck0")


class Body(NamedTuple):
    position: np.ndarray  # metres, Y up, facing +Z
    normal: np.ndarray
    faces: np.ndarray
    bone: np.ndarray      # joaat of the bone, 8 per point, as in fit.mgf
    weight: np.ndarray
    names: list           # every bone of the skeleton
    places: np.ndarray    # where each one is


def joaat(name):
    value = 0
    for byte in name.lower().encode():
        value = (value + byte) * 1025 & 0xFFFFFFFF
        value ^= value >> 6
    value = value * 9 & 0xFFFFFFFF
    value ^= value >> 11
    return value * 32769 & 0xFFFFFFFF


def read_glb(data):
    """A body as written by `vicerpf convert`."""
    size, = struct.unpack_from("<I", data, 12)
    document, binary = json.loads(data[20:20 + size]), data[28 + size:]
    kinds = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}
    widths = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

    def take(index):
        entry = document["accessors"][index]
        view = document["bufferViews"][entry["bufferView"]]
        kind, width = np.dtype(kinds[entry["componentType"]]), widths[entry["type"]]
        return np.ndarray((entry["count"], width), kind, binary,
                          view.get("byteOffset", 0) + entry.get("byteOffset", 0),
                          (view.get("byteStride", kind.itemsize * width), kind.itemsize)).copy()

    part, skin = document["meshes"][0]["primitives"][0], document["skins"][0]
    field = {name: take(index) for name, index in part["attributes"].items()}
    names = [document["nodes"][i]["name"] for i in skin["joints"]]
    places = np.linalg.inv(take(skin["inverseBindMatrices"]).reshape(-1, 4, 4))[:, 3, :3]
    hashes = np.array([joaat(n) for n in names], "<u4")
    bone = hashes[np.hstack([field["JOINTS_0"], field["JOINTS_1"]])]
    weight = np.hstack([field["WEIGHTS_0"], field["WEIGHTS_1"]]).astype("<f4")
    return Body(field["POSITION"], field["NORMAL"], take(part["indices"]).reshape(-1, 3), bone,
                weight / np.maximum(weight.sum(1, keepdims=True), 1e-6), names, places)


def extract(game, target=BODIES):
    """Saves both bodies in `reference/bodies`. They are game data: not to be shared."""
    game = pathlib.Path(game)
    exe, packs = game / "game_scarlett_master.exe", game / "packs.rpf"
    if not exe.is_file() or not packs.is_file():
        raise Problem("error.no_game_at", folder=str(game))
    if not TOOL.is_file():
        raise Problem("error.tool_missing", tool="vicerpf")
    target.mkdir(parents=True, exist_ok=True)
    for who, (skeleton, parts) in PARTS.items():
        found = []
        with tempfile.TemporaryDirectory() as folder:
            for archive, entry in parts:
                done = subprocess.run(
                    [str(TOOL), "--exe", str(exe), "convert", f"{packs}/{archive}.rpf", "-o", folder,
                     "--join", f"{entry}.zdd", "--skeleton", f"{packs}/{SKELETONS}.rpf/{skeleton}.zft", "--overwrite"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                    env=paths.VICERPF_ENV, creationflags=subprocess.CREATE_NO_WINDOW)
                files = list(pathlib.Path(folder).rglob(f"{entry}*.glb"))
                if done.returncode or len(files) != 1:
                    raise Problem("error.vicerpf", said=(done.stderr or done.stdout).strip()[-200:])
                found.append(read_glb(files[0].read_bytes()))
        starts = np.cumsum([0] + [len(b.position) for b in found[:-1]])
        join = lambda field: np.concatenate([getattr(b, field) for b in found])
        np.savez_compressed(target / f"{who}.npz", position=join("position"), normal=join("normal"),
                            faces=np.concatenate([b.faces + s for b, s in zip(found, starts)]), bone=join("bone"),
                            weight=join("weight"), names=np.array(found[0].names), places=found[0].places)


@functools.cache
def load(who, folder=BODIES):
    """The body, or None if it has not been extracted from the game yet."""
    file = folder / f"{who}.npz"
    if not file.is_file():
        return None
    with np.load(file) as data:
        return Body(**{n: data[n] for n in ("position", "normal", "faces", "bone", "weight")},
                    names=data["names"].tolist(), places=data["places"])


def _on_line(points, corners):
    """The nearest point of a broken line, for each point."""
    best, near = np.full(len(points), np.inf), np.zeros_like(points)
    for a, b in zip(corners, corners[1:]):
        step = b - a
        share = np.clip((points - a) @ step / (step @ step), 0, 1)
        place = a + share[:, None] * step
        far = ((points - place) ** 2).sum(1)
        near[far < best] = place[far < best]
        best = np.minimum(best, far)
    return near


# Heights (metres over the hips) that a garment of each place is expected to cover, and how much of the skin there has
# to be under cloth for the game to hide the body as with the original garments.
COVERAGE = {"tops": (-0.05, 0.35, 0.75), "jackets": (-0.05, 0.35, 0.75), "shorts": (-0.05, 0.05, 0.85),
            "dresses": (-0.25, 0.10, 0.80), "pants": (-0.85, -0.65, 0.60)}
HIPS_AND_THIGHS = (-0.35, 0.05, 0.80)
TRUNK_AND_THIGHS = ("pelvis", "spine", "thigh", "hip", "butt", "stomach", "calf", "knee")


def covered(body, position, faces, low, high):
    """Share of the skin of the trunk and thighs, between two heights, that has cloth right over it."""
    known = {joaat(n): n.lower() for n in body.names}
    main = body.bone[np.arange(len(body.bone)), body.weight.argmax(1)]
    trunk = np.array([any(k in known.get(int(b), "") for k in TRUNK_AND_THIGHS) for b in main])
    at = np.flatnonzero(trunk & (body.position[:, 1] >= low) & (body.position[:, 1] < high))[::4]
    if not len(at):
        return 1.0
    normal = np.asarray(body.normal[at], float)
    start = body.position[at] - normal * 0.015  # from just under the skin, outwards
    triangle = np.asarray(position, float)[faces]
    a, first, second = triangle[:, 0], triangle[:, 1] - triangle[:, 0], triangle[:, 2] - triangle[:, 0]
    hit = np.zeros(len(at), bool)
    for i in range(0, len(at), 64):  # Moller-Trumbore, a few rays at a time
        ray = normal[i:i + 64][:, None]
        p = np.cross(ray, second[None])
        det = (first[None] * p).sum(-1)
        inverse = 1 / np.where(np.abs(det) < 1e-12, np.inf, det)
        t = start[i:i + 64][:, None] - a[None]
        u = (t * p).sum(-1) * inverse
        q = np.cross(t, first[None])
        v = (ray * q).sum(-1) * inverse
        far = (second[None] * q).sum(-1) * inverse
        hit[i:i + 64] = ((u >= 0) & (v >= 0) & (u + v <= 1) & (far > 0) & (far < 0.12)).any(1)
    return float(hit.mean())


def pushes(body, position, bone, weight):
    """Where and how far each zone moves each point. Works for skin and for clothes alike.

    Clothes carry the same bones as the skin under them, so they grow with it, as in the game.
    """
    position = np.asarray(position, float)
    place = dict(zip(body.names, np.asarray(body.places, float)))
    axis = np.array([place[n] for n in SPINE])
    middle = np.zeros_like(position)  # the trunk grows from the spine, at the height of each point
    middle[:, 1] = position[:, 1]
    middle[:, 2] = np.interp(position[:, 1], axis[:, 1], axis[:, 2]) + 0.02
    out = {}
    for group, zones in ZONES.items():
        for zone, (line, most, bones) in zones.items():
            words = bones.split()
            table = {joaat(re.sub(r"_S_", f"_{side}_", name)): float(share)
                     for name, share in zip(words[::2], words[1::2]) for side in "LR"}
            keys = np.array(sorted(table), "<u4")
            at = np.searchsorted(keys, bone).clip(max=len(keys) - 1)
            part = (np.where(keys[at] == bone, np.array([table[int(k)] for k in keys])[at], 0) * weight).sum(1)
            if line == "trunk":
                center = middle
            else:
                left, right = (_on_line(position, [place[n.format(s)] for n in LINES[line]]) for s in "LR")
                center = np.where(position[:, :1] > 0, left, right)
            out[group, zone] = (position - center) * (part * most)[:, None]
    return out


def amounts(physique):
    """From the controls, {"weight": 0.3, "weight/arms": -0.2...}, to how much each zone grows, between -1 and 1.5."""
    return {(group, zone): float(np.clip(physique.get(group, 0) + physique.get(f"{group}/{zone}", 0), -1, 1.5))
            for group, zones in ZONES.items() for zone in zones}


def reshape(position, moves, physique):
    out = np.asarray(position, float)
    for key, amount in amounts(physique).items():
        if amount:
            out = out + moves[key] * (amount if amount > 0 else amount * 0.6)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        extract(sys.argv[1])
    except (ValueError, subprocess.TimeoutExpired) as error:
        sys.exit(f"Error: {error}")
    for name in PARTS:
        print(name, len(load(name).position), "points,", len(load(name).faces), "triangles")
