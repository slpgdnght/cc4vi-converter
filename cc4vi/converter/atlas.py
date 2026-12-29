"""Lays out a garment's texture again so that the print takes more room.

The game often shows reduced versions of the texture. Those of The Sims leave a lot of room
empty (the skin, other garments), so each piece of cloth is placed again larger, and those with
a print larger still. The mesh keeps its shape: only its UVs change.
"""
import numpy as np
from PIL import Image

from cc4vi.localization import Problem

SIDE = 2048
MARGIN = 12  # pixels between pieces, so that they do not mix when reduced


def islands(uv, faces, size):
    """The piece number of each point; pieces whose rectangles overlap go together."""
    _, key = np.unique(np.round(uv * size * 4).astype(int), axis=0, return_inverse=True)
    key = key.ravel()
    label, corner = np.arange(key.max() + 1), key[faces]
    while True:
        low = label.copy()
        np.minimum.at(low, corner.ravel(), np.repeat(label[corner].min(1), 3))
        low = low[low]
        if (low == label).all():
            break
        label = low
    _, piece = np.unique(label[key], return_inverse=True)
    piece = piece.ravel()
    while True:
        count = piece.max() + 1
        low = np.array([uv[piece == i].min(0) for i in range(count)]) * size
        high = np.array([uv[piece == i].max(0) for i in range(count)]) * size
        for a in range(count):
            hit = np.flatnonzero(((low < high[a]) & (high > low[a])).all(1))
            hit = hit[hit > a]
            if len(hit):
                piece[piece == hit[0]] = a
                piece = np.unique(piece, return_inverse=True)[1].ravel()
                break
        else:
            return piece, low, high


def pack(sizes):
    """The corner of each rectangle inside SIDE x SIDE, or None if they do not fit."""
    if (sizes > SIDE).any() or sizes.prod(1).sum() > SIDE * SIDE:
        return None
    placed, corners = np.empty((0, 4)), np.zeros((len(sizes), 2))
    for index in np.argsort(-sizes.max(1), kind="stable"):
        x, y = np.meshgrid(np.append(placed[:, 2], 0), np.append(placed[:, 3], 0))
        spots = np.unique(np.stack([y.ravel(), x.ravel()], 1), axis=0)[:, ::-1]
        ends = spots + sizes[index]
        free = (ends <= SIDE).all(1)
        free &= ~((spots[:, None] < placed[None, :, 2:]) & (ends[:, None] > placed[None, :, :2])
                  ).all(2).any(1)
        if not free.any():
            return None
        corners[index] = spots[free.argmax()]
        placed = np.vstack([placed, [*corners[index], *(corners[index] + sizes[index])]])
    return corners


def repack(uv, faces, image, model=None):
    """(uv, image). Unchanged if the UVs leave the texture or nothing is gained.

    With `model`, the image of another variant, the layout is decided from that one: so every
    variant of a garment shares the UVs and a single model.
    """
    size = np.array(image.size, float)
    if model is not None and model.size != image.size:
        raise Problem("error.variant_size")
    if uv.min() < 0 or uv.max() > 1:
        return uv, image
    piece, low, high = islands(uv, faces, size)
    low, high = np.floor(low), np.ceil(high) + 1
    rgb = image.convert("RGB")
    seen = rgb if model is None else model.convert("RGB")
    detail = []
    for a, b in zip(low, high):
        part = seen.crop((*a.astype(int), *b.astype(int)))
        small = part.resize([max(1, n // 8) for n in part.size], Image.BOX)
        soft = small.resize(part.size, Image.BILINEAR)
        detail.append(np.abs(np.asarray(part, float) - np.asarray(soft, float)).mean() + 0.5)
    area = (high - low).prod(1)
    detail = np.array(detail)
    relative, star = detail / np.average(detail, weights=area), (detail * area).argmax()
    best = None
    for strength in (0.5, 1, 1.5):  # how much pieces with a print are favoured
        weight = np.clip(relative ** strength, 0.6, 3)
        least, most = 0.0, 8.0
        for _ in range(10):
            scale = (least + most) / 2
            scales = weight * scale
            sizes = np.maximum(np.ceil((high - low) * scales[:, None]), 1) + 2 * MARGIN
            corners = pack(sizes)
            if corners is None:
                most = scale
                continue
            least = scale
            # No piece below half its original size.
            if scales.min() >= 0.5 and (best is None or scales[star] > best[1][star]):
                best = corners, scales
    if best is None or best[1][star] <= (SIDE / size).min():
        return uv, image
    corners, scales = best
    out = Image.new("RGB", (SIDE, SIDE), tuple(int(v) for v in np.asarray(rgb).mean((0, 1))))
    for a, b, corner, scale in zip(low, high, corners, scales):
        # The margin is filled with what surrounds the piece in the original.
        inner = np.maximum(np.ceil((b - a) * scale), 1)
        x, y = corner.astype(int)
        w, h = (inner + 2 * MARGIN).astype(int)
        step = 1 / scale
        start = a - MARGIN * step
        tile = rgb.transform((w, h), Image.AFFINE, (step, 0, start[0], 0, step, start[1]),
                             Image.BICUBIC)
        # There is nothing outside the image: the edge is repeated.
        columns = np.clip(np.arange(w), *_inside(start[0], step, w, size[0]))
        lines = np.clip(np.arange(h), *_inside(start[1], step, h, size[1]))
        out.paste(Image.fromarray(np.asarray(tile)[lines][:, columns]), (x, y))
    moved = (uv * size - low[piece]) * scales[piece][:, None] + corners[piece] + MARGIN
    return (moved / SIDE).astype(np.float32), out


def square(image):
    """The image at the size the game uses. UVs run from 0 to 1, so they do not change."""
    image = image.convert("RGB")
    return image if image.size == (SIDE, SIDE) else image.resize((SIDE, SIDE), Image.LANCZOS)


def _inside(start, step, count, limit):
    """First and last pixel of the piece that fall inside the original image."""
    return max(0, int(np.ceil((1 - start) / step))), min(count - 1, int((limit - 2 - start) / step))
