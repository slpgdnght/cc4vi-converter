"""Help: the whole process in a few steps."""
from PySide6.QtWidgets import QVBoxLayout, QWidget

from cc4vi.interface.widgets import card, column, label, page, scroll
from cc4vi.localization import t

SECTIONS = ("start", "fit", "game", "limits", "files")


class HelpPage(QWidget):
    def __init__(self, window):
        super().__init__()
        own, layout = page(t("nav.help"), t("help.about"))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(own)
        layout.addWidget(scroll(column(*(card(label(t(f"help.{s}"), "title"), label(t(f"help.{s}_text"), "", True))
                                         for s in SECTIONS), None, gap=12)), 1)

    def opened(self):
        pass

    def refresh(self):
        pass
