"""3D viewer: drag turns, right button moves, the wheel zooms and a double click recentres.

With a brush on, dragging over the garment retouches it; outside it, or with Ctrl, it still turns.
"""
import numpy as np
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QImage, QMatrix4x4, QVector3D, QVector4D
from PySide6.QtOpenGL import QOpenGLBuffer, QOpenGLShader, QOpenGLShaderProgram, QOpenGLTexture
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from cc4vi.converter import retouching

BACKGROUND = (0.169, 0.161, 0.173)  # theme.CARD
DEPTH, COLOR, TRIANGLES, FLOAT, DEPTH_TEST = 0x100, 0x4000, 4, 0x1406, 0x0B71
VERTEX = """#version 120
attribute vec3 place; attribute vec3 normal; attribute vec2 uv;
uniform mat4 view, shape; varying vec3 side, spot; varying vec2 at;
void main() { gl_Position = view * shape * vec4(place, 1.0); side = normal; at = uv; spot = place; }"""
FRAGMENT = """#version 120
uniform sampler2D cloth; uniform bool painted; uniform vec3 eye, lamp, brush; uniform float reach;
varying vec3 side, spot; varying vec2 at;
void main() {
    vec4 color = painted ? texture2D(cloth, at) : vec4(0.66, 0.61, 0.57, 1.0);
    if (color.a < 0.5) discard;
    vec3 n = normalize(side);
    float light = painted ? 0.5 + 0.5 * abs(dot(n, eye))
                          : 0.30 + 0.35 * max(dot(n, eye), 0.0) + 0.45 * max(dot(n, lamp), 0.0);
    color.rgb *= light;
    if (reach > 0.0) {
        float far = distance(spot, brush) / reach;
        if (far < 1.0) color.rgb = mix(color.rgb, vec3(0.996, 0.463, 0.769), far > 0.94 ? 0.9 : 0.3 * (1.0 - far));
    }
    gl_FragColor = vec4(color.rgb, 1.0);
}"""


def triangles(position, normal, uv, faces):
    return np.hstack([position, normal, uv])[faces.ravel()].astype("<f4").tobytes()


class Viewer(QOpenGLWidget):
    pressed = Signal(object, int)  # place touched and face
    dragged = Signal(object, object)  # place and how far it moved, in metres
    released = Signal()

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.brush, self.spot, self.touched, self.painting = 0.0, None, None, False
        self.mesh = None
        self.setMinimumSize(320, 320)
        self.setCursor(Qt.OpenHandCursor)
        self.pending, self.image, self.parts = {}, None, {}
        self.texture = self.program = None
        self.shape, self.show_body = QMatrix4x4(), True
        self.middle, self.size, self.mouse = QVector3D(0, 1, 0), 1.0, QPointF()
        self.home()

    def home(self):
        self.yaw, self.pitch, self.zoom, self.shift = 0.0, 0.0, 1.0, QPointF()
        self.update()

    def show_model(self, position, normal, uv, faces, body=None):
        low, high = position.min(0), position.max(0)
        self.middle = QVector3D(*map(float, (low + high) / 2))
        self.size = float((high - low).max())
        self.show_cloth(position, normal, uv, faces)
        self.show_person(body)

    def show_cloth(self, position, normal, uv, faces):
        """Changes the garment without moving the camera."""
        self.mesh = np.asarray(position, float), faces
        self.pending["cloth"] = triangles(position, normal, uv, faces)
        self.shape = QMatrix4x4()
        self.update()

    def show_person(self, body):
        self.pending["body"] = b""
        if body:
            points, corners = body
            # Points repeated at the joins share their light: otherwise the body looks patchy.
            same = np.unique(np.round(points, 4), axis=0, return_inverse=True)[1].ravel()
            flat = np.cross(points[corners[:, 1]] - points[corners[:, 0]], points[corners[:, 2]] - points[corners[:, 0]])
            smooth = np.zeros((same.max() + 1, 3))
            for corner in range(3):
                np.add.at(smooth, same[corners[:, corner]], flat)
            smooth /= np.maximum(np.linalg.norm(smooth, axis=1, keepdims=True), 1e-12)
            self.pending["body"] = triangles(points, smooth[same], np.zeros((len(points), 2)), corners)
        self.update()

    def paint_with(self, image):
        image = image.convert("RGBA")
        self.image = QImage(image.tobytes(), image.width, image.height, QImage.Format_RGBA8888).copy()
        self.update()

    def clear(self):
        self.pending, self.mesh = {"cloth": b"", "body": b""}, None
        self.update()

    def preview(self, scale, move):
        """Approximates a fit while the real one is being computed."""
        self.shape = QMatrix4x4()
        self.shape.translate(self.middle + QVector3D(*move))
        self.shape.scale(*scale)
        self.shape.translate(-self.middle)
        self.update()

    def initializeGL(self):
        self.program = QOpenGLShaderProgram(self)
        for kind, text in ((QOpenGLShader.Vertex, VERTEX), (QOpenGLShader.Fragment, FRAGMENT)):
            if not self.program.addShaderFromSourceCode(kind, text):
                raise RuntimeError(self.program.log())
        if not self.program.link():
            raise RuntimeError(self.program.log())

    def paintGL(self):
        gl = self.context().functions()
        gl.glClearColor(*BACKGROUND, 1)
        gl.glClear(COLOR | DEPTH)
        gl.glEnable(DEPTH_TEST)
        for name, data in self.pending.items():
            old = self.parts.pop(name, None)
            if old:
                old[0].destroy()
            if data:
                buffer = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
                buffer.create()
                buffer.bind()
                buffer.allocate(data, len(data))
                self.parts[name] = buffer, len(data) // 32
        self.pending = {}
        if self.image is not None:
            if self.texture:
                self.texture.destroy()
            self.texture = QOpenGLTexture(self.image)
            self.texture.setMinMagFilters(QOpenGLTexture.LinearMipMapLinear, QOpenGLTexture.Linear)
            self.texture.setMaximumAnisotropy(8)
            self.texture.setWrapMode(QOpenGLTexture.Repeat)
            self.image = None
        if "cloth" not in self.parts:
            return
        view, turn = self.camera()
        eye = turn.inverted()[0].mapVector(QVector3D(0, 0, 1))
        lamp = turn.inverted()[0].mapVector(QVector3D(-0.5, 0.6, 0.62))
        self.program.bind()
        self.program.setUniformValue("view", view)
        self.program.setUniformValue("eye", eye)
        self.program.setUniformValue("lamp", lamp)
        self.program.setUniformValue("brush", QVector3D(*map(float, self.spot if self.spot is not None else (0, 0, 0))))
        self.program.setUniformValue1i("cloth", 0)
        for name, (buffer, count) in self.parts.items():
            if name == "body" and not self.show_body:
                continue
            painted = name == "cloth" and self.texture is not None
            self.program.setUniformValue1i("painted", int(painted))
            self.program.setUniformValue1f("reach", self.brush if name == "cloth" and self.spot is not None else 0.0)
            self.program.setUniformValue("shape", self.shape if name == "cloth" else QMatrix4x4())
            if painted:
                self.texture.bind(0)
            buffer.bind()
            for field, offset, width in (("place", 0, 3), ("normal", 12, 3), ("uv", 24, 2)):
                self.program.enableAttributeArray(field)
                self.program.setAttributeBuffer(field, FLOAT, offset, width, 32)
            gl.glDrawArrays(TRIANGLES, 0, count)
            buffer.release()
        self.program.release()

    def camera(self):
        distance = self.size * 2.4 / self.zoom
        view = QMatrix4x4()
        view.perspective(30, self.width() / max(self.height(), 1), distance / 50, distance * 10)
        view.translate(self.shift.x(), self.shift.y(), -distance)
        view.rotate(self.pitch, 1, 0, 0)
        view.rotate(self.yaw, 0, 1, 0)
        turn = QMatrix4x4()
        turn.rotate(self.pitch, 1, 0, 0)
        turn.rotate(self.yaw, 0, 1, 0)
        view.translate(-self.middle)
        return view, turn

    def ray(self, mouse):
        back = self.camera()[0].inverted()[0]
        x, y = 2 * mouse.x() / max(self.width(), 1) - 1, 1 - 2 * mouse.y() / max(self.height(), 1)
        near, far = (back.map(QVector4D(x, y, z, 1)).toVector3DAffine() for z in (-1, 1))
        start, way = np.array(near.toTuple()), np.array((far - near).toTuple())
        return start, way / np.linalg.norm(way)

    def pick(self, mouse):
        return retouching.hit(*self.ray(mouse), *self.mesh) if self.mesh and len(self.mesh[1]) else None

    def set_brush(self, radius):
        """Brush radius in metres. With 0 there is no brush."""
        self.brush = radius
        if not radius:
            self.spot, self.painting = None, False
        self.update()

    def on_plane(self, mouse):
        """The point under the mouse at the same distance as the place where the stroke began."""
        start, way = self.ray(mouse)
        front = np.array(self.camera()[1].inverted()[0].mapVector(QVector3D(0, 0, 1)).toTuple())
        return start + way * ((self.touched - start) @ front / (way @ front))

    def mousePressEvent(self, event):
        self.mouse = event.position()
        if self.brush and event.button() == Qt.LeftButton and not event.modifiers() & Qt.ControlModifier:
            found = self.pick(self.mouse)
            if found:
                self.painting, self.touched, self.spot = True, found[0], found[0]
                self.pressed.emit(*found)

    def mouseReleaseEvent(self, event):
        if self.painting and event.button() == Qt.LeftButton:
            self.painting = False
            self.released.emit()

    def mouseMoveEvent(self, event):
        if self.painting:
            now, before = self.on_plane(event.position()), self.on_plane(self.mouse)
            self.mouse = event.position()
            found = self.pick(self.mouse)
            self.spot = found[0] if found else now
            self.dragged.emit(found[0] if found else None, now - before)
            self.update()
            return
        step, self.mouse = event.position() - self.mouse, event.position()
        if event.buttons() & Qt.LeftButton:
            self.yaw += step.x() * 0.5
            self.pitch = max(-89, min(89, self.pitch + step.y() * 0.5))
        elif event.buttons():
            unit = self.size * 1.3 / self.zoom / max(self.height(), 1)
            self.shift += QPointF(step.x() * unit, -step.y() * unit)
        elif self.brush:
            found = self.pick(self.mouse)
            self.spot = found[0] if found else None
        else:
            return
        self.update()

    def leaveEvent(self, event):
        if self.brush and not self.painting:
            self.spot = None
            self.update()

    def mouseDoubleClickEvent(self, event):
        if self.brush:
            self.mousePressEvent(event)
        else:
            self.home()

    def wheelEvent(self, event):
        self.zoom = max(0.3, min(12, self.zoom * 1.0015 ** event.angleDelta().y()))
        self.update()
