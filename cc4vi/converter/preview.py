"""A simple preview (front and back) without any 3D program."""
import numpy as np
from PIL import Image


def render(position, normal, uv, faces, image, size=640, body=None):
    """`body`: points and faces of a body drawn in grey under the garment."""
    layers = [(position, normal, uv, faces, np.asarray(image.convert("RGBA"), dtype=float))]
    if body:
        points, triangles = body
        flat = np.cross(points[triangles[:, 1]] - points[triangles[:, 0]],
                        points[triangles[:, 2]] - points[triangles[:, 0]])
        smooth = np.zeros_like(points)
        for corner in range(3):
            np.add.at(smooth, triangles[:, corner], flat)
        smooth /= np.maximum(np.linalg.norm(smooth, axis=1, keepdims=True), 1e-12)
        layers.append((points, smooth, np.zeros((len(points), 2)), triangles,
                       np.full((1, 1, 4), 150.0)))
    middle = (position.min(0) + position.max(0)) / 2
    scale = size * 0.92 / (position.max(0) - position.min(0))[:2].max()
    sheet = Image.new("RGB", (size * 2, size))
    for index, side in enumerate((1, -1)):
        color = np.full((size, size, 3), 205.0)
        depth = np.full((size, size), -np.inf)
        for layer in layers:
            draw(color, depth, layer, middle, scale, side)
        sheet.paste(Image.fromarray(color.clip(0, 255).astype("uint8")), (size * index, 0))
    return sheet


def trace(position, normal, uv, faces, image, size):
    """What is seen from the front and the back: (u, v, light) of each pixel. Good for every variant."""
    layer = position, normal, uv, faces, np.asarray(image.convert("RGBA"), dtype=float)
    middle = (position.min(0) + position.max(0)) / 2
    scale = size * 0.92 / (position.max(0) - position.min(0))[:2].max()
    views = []
    for side in (1, -1):
        seen, depth = np.zeros((size, size, 3)), np.full((size, size), -np.inf)
        draw(seen, depth, layer, middle, scale, side, plain=True)
        views.append(seen)
    return np.concatenate(views, 1)


def paint(seen, image, background=(222, 222, 224)):
    """Paints what `trace` returned with the texture of one variant."""
    texture = np.asarray(image.convert("RGB"))
    height, width = texture.shape[:2]
    u, v, light = np.moveaxis(seen, -1, 0)
    color = texture[(v * height).astype(int) % height, (u * width).astype(int) % width] * light[..., None]
    return Image.fromarray(np.where(light[..., None] > 0, color, background).clip(0, 255).astype("uint8"))


def draw(color, depth, layer, middle, scale, side, plain=False):
    position, normal, uv, faces, texture = layer
    size = len(color)
    height, width = texture.shape[:2]
    x = (position[:, 0] - middle[0]) * scale * side + size / 2
    y = size / 2 - (position[:, 1] - middle[1]) * scale
    z = position[:, 2] * side
    for face in faces:
        fx, fy = x[face], y[face]
        area = (fx[1] - fx[0]) * (fy[2] - fy[0]) - (fx[2] - fx[0]) * (fy[1] - fy[0])
        x0, x1 = max(int(fx.min()), 0), min(int(fx.max()) + 2, size)
        y0, y1 = max(int(fy.min()), 0), min(int(fy.max()) + 2, size)
        if abs(area) < 1e-9 or x0 >= x1 or y0 >= y1:
            continue
        gy, gx = np.mgrid[y0:y1, x0:x1] + 0.5
        b = ((gx - fx[0]) * (fy[2] - fy[0]) - (fx[2] - fx[0]) * (gy - fy[0])) / area
        c = ((fx[1] - fx[0]) * (gy - fy[0]) - (gx - fx[0]) * (fy[1] - fy[0])) / area
        weight = np.stack([1 - b - c, b, c], -1)
        pixel_z = weight @ z[face]
        u, v = np.moveaxis(weight @ uv[face], -1, 0)
        sample = texture[(np.nan_to_num(v) * height).astype(int) % height,
                         (np.nan_to_num(u) * width).astype(int) % width]
        hit = ((weight >= -1e-6).all(-1) & (pixel_z > depth[y0:y1, x0:x1])
               & (sample[..., 3] >= 128))
        light = 0.55 + 0.45 * np.abs(weight @ normal[face][:, 2])
        found = np.stack([u, v, light], -1) if plain else sample[..., :3] * light[..., None]
        color[y0:y1, x0:x1][hit] = np.nan_to_num(found)[hit]
        depth[y0:y1, x0:x1][hit] = pixel_z[hit]
