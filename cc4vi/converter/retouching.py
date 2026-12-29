"""Hand retouching of a fitted garment: inflate, push in, move, smooth and erase.

The edits are kept apart and applied again if the garment is fitted once more with another size.
"""
import hashlib

import numpy as np

from cc4vi.converter import fitting
from cc4vi.localization import Problem

TOOLS = ("move", "inflate", "push", "smooth", "erase", "erase_piece")
UNDO = 60


class Sheet:
    def __init__(self, data, edits=None):
        self.parts = fitting.split_fit(data)
        self.base = fitting.read_fit(data)
        self.stamp = hashlib.sha256(data).hexdigest()
        # Points repeated along the seams move together.
        _, first, self.group = np.unique(np.round(self.base.position, 5), axis=0, return_index=True, return_inverse=True)
        self.group = self.group.ravel()
        self.rest = self.base.position[first].astype(float)
        self.first = first
        corners = self.group[self.base.faces]
        pairs = np.unique(np.sort(np.concatenate([corners[:, [0, 1]], corners[:, [1, 2]], corners[:, [2, 0]]]), 1), axis=0)
        self.links = pairs[pairs[:, 0] != pairs[:, 1]]
        self.offset, self.gone = np.zeros_like(self.rest), np.zeros(len(self.base.faces), bool)
        self.steps = []
        if edits:
            self.load(edits)

    # ---- the garment as it is now ----

    @property
    def position(self):
        return self.base.position + self.offset[self.group]

    @property
    def faces(self):
        return self.base.faces[~self.gone]

    @property
    def normal(self):
        """Modmee's normals, corrected by how much each face has turned."""
        if not self.offset.any():
            return self.base.normal
        out = self.base.normal + self._bend(self.rest + self.offset) - self._bend(self.rest)
        return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)

    def _bend(self, points):
        """The normal of each point from the shape. Touching layers of a double cloth do not mix."""
        place = points[self.group]
        a, b, c = (place[self.base.faces[:, k]] for k in range(3))
        flat, total = np.cross(b - a, c - a), np.zeros_like(place)
        for k in range(3):
            np.add.at(total, self.base.faces[:, k], flat)
        return total / np.maximum(np.linalg.norm(total, axis=1, keepdims=True), 1e-12)

    def changed(self):
        return bool(self.gone.any() or np.abs(self.offset).max() > 1e-6)

    # ---- brushes. `shown`: where each point is seen now, which changes with the physique in the viewer ----

    def remember(self):
        self.steps = [*self.steps[1 - UNDO:], (self.offset.copy(), self.gone.copy())]

    def undo(self):
        if self.steps:
            self.offset, self.gone = self.steps.pop()

    def clear(self):
        self.remember()
        self.offset, self.gone = np.zeros_like(self.offset), np.zeros_like(self.gone)

    def reach(self, shown, place, radius):
        """How much the brush touches each point: 1 at the centre and 0 at the rim."""
        far = np.linalg.norm(shown[self.first] - place, axis=1) / radius
        return np.where(far < 1, (1 - np.minimum(far, 1) ** 2) ** 2, 0)

    def push(self, touch, move):
        self.offset = self.offset + touch[:, None] * np.asarray(move, float)

    def smooth(self, touch):
        points = self.rest + self.offset
        total, count = np.zeros_like(points), np.zeros(len(points))
        for a, b in (self.links.T, self.links.T[::-1]):
            np.add.at(total, a, points[b])
            np.add.at(count, a, 1)
        middle = np.where(count[:, None] > 0, total / np.maximum(count, 1)[:, None], points)
        self.offset = self.offset + (middle - points) * touch[:, None]

    def erase(self, shown, place, radius):
        middle = shown[self.base.faces].mean(1)
        self._drop(np.linalg.norm(middle - place, axis=1) < radius)

    def erase_piece(self, face):
        """Removes the whole loose piece a face belongs to: a button, a pocket, a layer."""
        label = np.arange(len(self.rest))
        while True:
            low = np.minimum(label[self.links[:, 0]], label[self.links[:, 1]])
            new = label.copy()
            np.minimum.at(new, self.links[:, 0], low)
            np.minimum.at(new, self.links[:, 1], low)
            new = new[new]
            if (new == label).all():
                break
            label = new
        piece = label[self.group[self.base.faces[:, 0]]]
        self._drop(piece == piece[face])

    def _drop(self, some):
        gone = self.gone | some
        if gone.all():
            raise Problem("error.erase_all")
        self.gone = gone

    def face_at(self, visible):
        """The original number of one of the remaining faces."""
        return int(np.flatnonzero(~self.gone)[visible])

    # ---- saving ----

    def data(self):
        """fit.mgf with the edits, without the points no face uses any more."""
        if not self.changed():
            return fitting.join_fit(*self.parts)
        head, vertices, _, *rest = self.parts
        used, faces = np.unique(self.faces, return_inverse=True)
        vertices = vertices[used].copy()
        for field, value in (("position", self.position), ("normal", self.normal)):
            value = value[used]
            vertices[field] = np.stack([value[:, 0], -value[:, 2], value[:, 1]], -1)
        return fitting.join_fit(head, vertices, faces.ravel().astype("<u4"), *rest)

    def _marks(self):
        """What identifies each point and face if the garment is fitted again: print and place."""
        low, high = self.rest.min(0), self.rest.max(0)
        place = (self.base.position - low) / (high - low) * 0.5
        mark = np.hstack([self.base.uv, place])
        return mark[self.first], mark[self.base.faces].mean(1)

    def save(self, path):
        points, faces = self._marks()
        np.savez_compressed(path, stamp=self.stamp, offset=self.offset, gone=self.gone,
                            points=points, faces=faces)

    def load(self, path):
        with np.load(path) as saved:
            offset, gone = saved["offset"].astype(float), saved["gone"]
            if str(saved["stamp"]) != self.stamp:
                points, faces = self._marks()
                offset = offset[nearest(points, saved["points"])]
                gone = gone[nearest(faces, saved["faces"])] if gone.any() else np.zeros(len(faces), bool)
            self.offset, self.gone = offset, gone


def nearest(points, known):
    """The number of the known point nearest to each point."""
    points, known = points.astype(float), known.astype(float)
    square, out = (known ** 2).sum(1), []
    for part in np.array_split(points, max(1, len(points) // 1000)):
        out.append((square - 2 * part @ known.T).argmin(1))
    return np.concatenate(out)


def hit(start, way, points, faces):
    """First face a ray touches: (place, face), or None."""
    a, b, c = (points[faces[:, k]] for k in range(3))
    ab, ac = b - a, c - a
    p = np.cross(way, ac)
    size = (ab * p).sum(1)
    safe = np.where(np.abs(size) < 1e-14, np.inf, size)
    t = start - a
    u = (t * p).sum(1) / safe
    q = np.cross(t, ab)
    v = (q @ way) / safe
    far = (ac * q).sum(1) / safe
    good = (u >= 0) & (v >= 0) & (u + v <= 1) & (far > 1e-6) & np.isfinite(safe)
    if not good.any():
        return None
    face = int(np.where(good, far, np.inf).argmin())
    return start + way * far[face], face
