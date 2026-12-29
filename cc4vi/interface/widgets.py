"""Small pieces the pages share."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from cc4vi.interface import theme


def label(text="", kind="", wrap=False, tone=""):
    out = QLabel(text, objectName=kind, wordWrap=wrap)
    if tone:
        out.setProperty("tone", tone)
    return out


def set_tone(widget, tone):
    widget.setProperty("tone", tone)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def button(text, slot, main=False, icon="", tip=""):
    out = QPushButton(text, objectName="main" if main else "", toolTip=tip)
    if icon:
        out.setIcon(theme.icon(icon, theme.ACCENT_TEXT if main else theme.TEXT))
    out.clicked.connect(lambda: slot())
    return out


def _fill(layout, parts):
    for part in parts:
        if part is None:
            layout.addStretch()
        elif isinstance(part, QWidget):
            layout.addWidget(part)
        else:
            layout.addLayout(part)
    return layout


def row(*parts, gap=8):
    """Widgets side by side. None is empty space that grows."""
    out = QHBoxLayout()
    out.setSpacing(gap)
    return _fill(out, parts)


def column(*parts, kind="", margin=0, gap=8):
    box = QFrame(objectName=kind) if kind else QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(gap)
    _fill(layout, parts)
    return box


def card(*parts):
    return column(*parts, kind="card", margin=16)


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())


def page(heading, about, *actions):
    """A page: title, one line of explanation and actions. Returns (page, layout for its contents)."""
    out = QWidget(objectName="page")
    layout = QVBoxLayout(out)
    layout.setContentsMargins(22, 18, 22, 14)
    layout.setSpacing(12)
    titles = column(label(heading, "heading"), label(about, "soft", True), gap=2)
    line = row(titles, *actions)
    line.setStretch(0, 1)
    layout.addLayout(line)
    return out, layout


def scroll(widget):
    out = QScrollArea(widgetResizable=True, frameShape=QScrollArea.NoFrame)
    out.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    out.setWidget(widget)
    return out
