"""Writes a GLB (glTF 2.0) with one mesh and its texture inside."""
import io
import json
import struct

import numpy as np
from PIL import Image


def write(path, name, position, normal, uv, faces, image, extras, skin=None):
    """`skin`: (names, parents, positions of the bones, weights per point and bone)."""
    png = io.BytesIO()
    image.save(png, "PNG")
    chunks, views = [], []

    def view(data, target=None):
        offset = sum(map(len, chunks))
        chunks.append(data + bytes(-len(data) % 4))
        views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(data),
                      **({"target": target} if target else {})})
        return len(views) - 1

    length = np.linalg.norm(normal, axis=1, keepdims=True)
    normal = np.where(length > 1e-6, normal / np.maximum(length, 1e-6), (0, 1, 0))
    accessors = []
    for array, kind in ((position, "VEC3"), (normal, "VEC3"), (uv, "VEC2")):
        accessors.append({"bufferView": view(array.astype("<f4").tobytes(), 34962),
                          "componentType": 5126, "count": len(array), "type": kind})
    accessors[0]["min"] = position.min(0).tolist()
    accessors[0]["max"] = position.max(0).tolist()
    accessors.append({"bufferView": view(faces.astype("<u4").tobytes(), 34963),
                      "componentType": 5125, "count": int(faces.size), "type": "SCALAR"})
    picture = view(png.getvalue())
    alpha = image.getchannel("A").getextrema()[0] < 128
    attributes = {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2}
    nodes, scene, extra = [{"mesh": 0, "name": name}], [0], {}
    if skin:
        names, parents, places, weight = skin
        top = np.argsort(-weight, axis=1, kind="stable")[:, :4]
        share = np.take_along_axis(weight, top, 1)
        share /= share.sum(1, keepdims=True)
        top = np.where(share > 0, top, 0)
        inverse = np.tile(np.eye(4), (len(names), 1, 1))
        inverse[:, 3, :3] = -places  # by columns, as glTF wants
        for array, kind, code, target in ((top.astype("u1"), "VEC4", 5121, 34962),
                                          (share.astype("<f4"), "VEC4", 5126, 34962),
                                          (inverse.astype("<f4"), "MAT4", 5126, None)):
            accessors.append({"bufferView": view(array.tobytes(), target), "componentType": code,
                              "count": len(array), "type": kind})
        attributes |= {"JOINTS_0": 4, "WEIGHTS_0": 5}
        for index, bone in enumerate(names):
            parent = parents[index]
            origin = places[index] - (places[parent] if parent is not None else 0)
            children = [i + 1 for i, p in enumerate(parents) if p == index]
            nodes.append({"name": bone, "translation": origin.tolist(),
                          **({"children": children} if children else {})})
        nodes[0]["skin"] = 0
        root = parents.index(None) + 1
        scene.append(root)
        extra = {"skins": [{"joints": list(range(1, len(names) + 1)), "skeleton": root,
                            "inverseBindMatrices": 6}]}
    document = {
        "asset": {"version": "2.0", "generator": "CC4VI Converter"},
        "scene": 0, "scenes": [{"nodes": scene}], "nodes": nodes, **extra,
        "meshes": [{"name": name, "extras": extras, "primitives": [{
            "attributes": attributes,
            "indices": 3, "material": 0}]}],
        "materials": [{"name": name, "doubleSided": True,
                       **({"alphaMode": "MASK", "alphaCutoff": 0.5} if alpha else {}),
                       "pbrMetallicRoughness": {"baseColorTexture": {"index": 0},
                                                "metallicFactor": 0, "roughnessFactor": 0.9}}],
        "textures": [{"source": 0, "sampler": 0}],
        "samplers": [{"magFilter": 9729, "minFilter": 9987}],
        "images": [{"bufferView": picture, "mimeType": "image/png"}],
        "accessors": accessors, "bufferViews": views,
        "buffers": [{"byteLength": sum(map(len, chunks))}],
    }
    text = json.dumps(document, ensure_ascii=False).encode()
    text += b" " * (-len(text) % 4)
    body = b"".join(chunks)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(body))
                     + struct.pack("<I4s", len(text), b"JSON") + text
                     + struct.pack("<I4s", len(body), b"BIN\0") + body)


def picture(data):
    """The image of a GLB written by `write`."""
    found = []
    rework(data, lambda uv, faces, image: (uv, found.append(image) or image))
    return found[0]


def read(data):
    """(positions, normals, uv, faces, image) of a GLB written by `write`."""
    size, = struct.unpack_from("<I", data, 12)
    document, binary = json.loads(data[20:20 + size]), data[28 + size:]

    def raw(view):
        view = document["bufferViews"][view]
        return binary[view["byteOffset"]:view["byteOffset"] + view["byteLength"]]

    part = document["meshes"][0]["primitives"][0]
    arrays = [np.frombuffer(raw(document["accessors"][part["attributes"][name]]["bufferView"]), "<f4").reshape(-1, n)
              for name, n in (("POSITION", 3), ("NORMAL", 3), ("TEXCOORD_0", 2))]
    faces = np.frombuffer(raw(document["accessors"][part["indices"]]["bufferView"]), "<u4").reshape(-1, 3)
    return *arrays, faces, Image.open(io.BytesIO(raw(document["images"][0]["bufferView"])))


def rework(data, change, move=None):
    """Changes a GLB written by `write`.

    `change(uv, faces, image) -> (uv, image)`; `move(positions) -> positions`.
    """
    size, = struct.unpack_from("<I", data, 12)
    document, binary = json.loads(data[20:20 + size]), data[28 + size:]
    part = document["meshes"][0]["primitives"][0]

    def raw(view):
        view = document["bufferViews"][view]
        return binary[view["byteOffset"]:view["byteOffset"] + view["byteLength"]]

    at = document["accessors"][part["attributes"]["TEXCOORD_0"]]["bufferView"]
    faces = document["accessors"][part["indices"]]["bufferView"]
    picture = document["images"][0]["bufferView"]
    uv, image = change(np.frombuffer(raw(at), "<f4").reshape(-1, 2),
                       np.frombuffer(raw(faces), "<u4").reshape(-1, 3),
                       Image.open(io.BytesIO(raw(picture))))
    png = io.BytesIO()
    image.save(png, "PNG")
    new, body = {at: uv.astype("<f4").tobytes(), picture: png.getvalue()}, b""
    if move:
        points = document["accessors"][part["attributes"]["POSITION"]]
        moved = move(np.frombuffer(raw(points["bufferView"]), "<f4").reshape(-1, 3)).astype("<f4")
        points["min"], points["max"] = moved.min(0).tolist(), moved.max(0).tolist()
        new[points["bufferView"]] = moved.tobytes()
    for index, view in enumerate(document["bufferViews"]):
        block = new.get(index) or raw(index)
        view["byteOffset"], view["byteLength"] = len(body), len(block)
        body += block + bytes(-len(block) % 4)
    document["buffers"][0]["byteLength"] = len(body)
    text = json.dumps(document).encode()
    text += b" " * (-len(text) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(body))
            + struct.pack("<I4s", len(text), b"JSON") + text
            + struct.pack("<I4s", len(body), b"BIN\0") + body)
