"""A simplified skeleton for the GLB, with names other programs know.

The .package does not hold the bone positions (they are in the base game of The Sims 4). They are
ESTIMATED: each joint goes where the bone and its parent share the weight.
"""
import numpy as np


def fnv32(name):
    value = 0x811C9DC5
    for byte in name.lower().encode():
        value = value * 0x01000193 & 0xFFFFFFFF ^ byte
    return value


def tree():
    """Final bone -> (parent, Sims bones merged into it)."""
    bones = {"Hips": (None, ["Pelvis"]), "Spine": ("Hips", ["Spine0"]),
             "Spine1": ("Spine", ["Spine1"]), "Spine2": ("Spine1", ["Spine2"]),
             "Neck": ("Spine2", ["Neck"]), "Head": ("Neck", ["Head"])}
    for side, s in (("Left", "L"), ("Right", "R")):
        fingers = [f"{s}_{f}{i}" for f in ("Thumb", "Index", "Mid", "Ring", "Pinky") for i in range(3)]
        bones |= {
            f"{side}Shoulder": ("Spine2", [f"{s}_Clavicle"]),
            f"{side}Arm": (f"{side}Shoulder", [f"{s}_ShoulderTwist", f"{s}_UpperArm"]),
            f"{side}ForeArm": (f"{side}Arm", [f"{s}_Forearm"]),
            f"{side}Hand": (f"{side}ForeArm", [f"{s}_Hand", *fingers]),
            f"{side}UpLeg": ("Hips", [f"{s}_ThighTwist", f"{s}_Thigh"]),
            f"{side}Leg": (f"{side}UpLeg", [f"{s}_Calf"]),
            f"{side}Foot": (f"{side}Leg", [f"{s}_Foot"]),
            f"{side}ToeBase": (f"{side}Foot", [f"{s}_Toe"]),
        }
    return bones


TREE = tree()
NAMES = tuple(TREE)
# Helpers without a known name, placed by their weights: forearm twist and elbow.
OWNER = {0x4596109B: "LeftForeArm", 0x86BA0AB9: "RightForeArm",
         0x01B12863: "LeftArm", 0x0CFDEDB1: "RightArm"}
OWNER |= {fnv32(f"b__cas_{s}_Breast__"): "Spine2" for s in "LR"}
OWNER |= {fnv32(f"b__{b}__"): name for name, (_, group) in TREE.items() for b in group}
# Without these joints, fitting by bones is no use for the upper body.
NEEDED = {"Neck", "LeftArm", "RightArm", "LeftForeArm", "RightForeArm", "LeftHand", "RightHand",
          "LeftUpLeg", "RightUpLeg"}


def weights(mesh):
    """Weights of each point on the bones of NAMES."""
    out = np.zeros((len(mesh.position), len(NAMES)))
    rows = np.arange(len(out))
    owner = {b: OWNER[b] for b in mesh.bones if b in OWNER}
    share = {b: (mesh.weights * (mesh.joints == i)).sum(1) for i, b in enumerate(mesh.bones)}
    for bone in share.keys() - owner.keys():
        # Helper without a known name (skirts, for instance): it goes with the bone that shares most of its points.
        beside = {b: share[bone] @ share[b] for b in owner}
        owner[bone] = OWNER[max(beside, key=beside.get)] if any(beside.values()) else "Hips"
    for k in range(mesh.joints.shape[1]):
        used = mesh.weights[:, k] > 0
        column = np.zeros(len(out), int)
        for index, bone in enumerate(mesh.bones):
            here = used & (mesh.joints[:, k] == index)
            column[here] = NAMES.index(owner[bone])
        out[rows[used], column[used]] += mesh.weights[used, k]
    return out / np.maximum(out.sum(1, keepdims=True), 1e-9)


def estimate(position, weight):
    """(names, parents, positions), or None if the mesh is not enough to estimate them.

    Bones the garment does not use (the legs in a T-shirt) are left out: with an invented
    position they would spoil the scale of the fit.
    """
    found = {}
    for index, name in enumerate(NAMES):
        parent = TREE[name][0]
        shared = weight[:, index] * (weight[:, NAMES.index(parent)] if parent else 1)
        if shared.sum() > 0.5:
            found[name] = shared @ position / shared.sum()
    if not NEEDED <= found.keys():
        return None
    # The body is symmetric: both sides are averaged.
    for name in [n for n in found if n.startswith("Left")]:
        other = "Right" + name[4:]
        if other in found:
            middle = (found[name] + found[other] * (-1, 1, 1)) / 2
            found[name], found[other] = middle, middle * (-1, 1, 1)
    for name in ("Hips", "Spine", "Spine1", "Spine2", "Neck", "Head"):
        if name in found:
            found[name] = found[name] * (0, 1, 1)
    names = [n for n in NAMES if n in found]
    parents = []
    for name in names:
        parent = TREE[name][0]
        while parent and parent not in found:
            parent = TREE[parent][0]
        parents.append(names.index(parent) if parent else None)
    return names, parents, np.array([found[n] for n in names])


def cuffs_at_wrist(joints, position):
    """Moves the hand joint to the end of the sleeve if the sleeve covers the hand.

    The target body has a bent hand, which would open the cuff: this way the sleeve is shortened and
    ends at the wrist. `position`: cloth only, no skin. Returns (joints, metres moved).
    """
    names, parents, places = joints
    places, moved = places.copy(), 0.0
    for side, sign in (("Left", 1), ("Right", -1)):
        elbow, hand = (places[names.index(side + part)] for part in ("ForeArm", "Hand"))
        length = np.linalg.norm(hand - elbow)
        along = (hand - elbow) / length
        beside = position[position[:, 0] * sign > abs(elbow[0])]
        past = ((beside - elbow) @ along).max(initial=0) - length
        if 0.01 < past < 0.12:  # any longer would be a glove or a sleeve that covers the fingers
            places[names.index(side + "Hand")] = hand + along * past
            moved = max(moved, past)
    return (names, parents, places), moved
