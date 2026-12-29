"""Collections: groups of garments that can be turned on or off for the game."""
import json

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QInputDialog, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from cc4vi.converter import catalog
from cc4vi.interface.widgets import button, column, label, page, row
from cc4vi.localization import t


class CollectionsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_, self.library = window, window.library
        own, layout = page(t("nav.collections"), t("collections.about"), button(t("collections.new"), self.new, True, "add"))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(own)
        self.names, self.inside = QListWidget(), QListWidget(iconSize=QSize(56, 56))
        self.inside.setSelectionMode(QListWidget.ExtendedSelection)
        self.names.itemChanged.connect(self.turn)
        self.names.currentItemChanged.connect(lambda: self.fill())
        self.title = label("", "title")
        self.buttons = (button(t("collections.rename"), self.rename), button(t("collections.delete"), self.delete))
        self.out = button(t("collections.take_out"), self.take_out)
        left = column(label(t("collections.tick"), "soft", True), self.names, row(*self.buttons), kind="column", margin=12)
        right = column(self.title, self.inside, row(self.out, None), kind="column", margin=12)
        line = row(left, right, gap=10)
        line.setStretch(0, 2)
        line.setStretch(1, 3)
        layout.addLayout(line, 1)
        self.refresh()

    def opened(self):
        self.refresh()

    def refresh(self):
        self.groups = catalog.collections_of(self.library)
        with catalog.connect(self.library) as base:
            self.rows = {r["id"]: r for r in catalog.garments_of(base)}
        keep = self.current()
        self.names.blockSignals(True)
        self.names.clear()
        for group in self.groups:
            item = QListWidgetItem(f"{group['name']}\n{t('count.garments', count=len(group['garments']))}")
            item.setData(Qt.UserRole, group["name"])
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if group["active"] else Qt.Unchecked)
            self.names.addItem(item)
            if group["name"] == keep or not self.names.currentItem():
                self.names.setCurrentItem(item)
        self.names.blockSignals(False)
        self.fill()

    def current(self):
        item = self.names.currentItem()
        return item.data(Qt.UserRole) if item else None

    def fill(self):
        group = next((g for g in self.groups if g["name"] == self.current()), None)
        for widget in (*self.buttons, self.out):
            widget.setEnabled(bool(group))
        self.title.setText(group["name"] if group else t("collections.none"))
        self.inside.clear()
        for ident in sorted(group["garments"] if group else (), key=lambda i: self.rows[i]["name"] if i in self.rows else ""):
            if ident in self.rows:
                shown = json.loads(self.rows[ident]["shown"])
                picture = self.library / "garments" / ident / f"{shown[0]:02d}.jpg" if shown else ""
                item = QListWidgetItem(QIcon(str(picture)), self.rows[ident]["name"])
                item.setData(Qt.UserRole, ident)
                self.inside.addItem(item)

    def change(self, work):
        try:
            work()
        except ValueError as error:
            self.window_.warn(t("nav.collections"), str(error))
            self.refresh()
            return False
        self.window_.changed()
        return True

    def turn(self, item):
        name, on = item.data(Qt.UserRole), item.checkState() == Qt.Checked
        self.change(lambda: catalog.set_collection(self.library, name, active=on))

    def new(self, idents=()):
        name, good = QInputDialog.getText(self, t("collections.new"), t("collections.name"))
        if good and self.change(lambda: catalog.set_collection(self.library, name)):
            catalog.collect(self.library, name.strip(), list(idents), True)
            self.window_.changed()

    def rename(self):
        old = self.current()
        name, good = QInputDialog.getText(self, t("collections.rename"), t("collections.name"), text=old)
        if good:
            self.change(lambda: catalog.set_collection(self.library, old, new_name=name))

    def delete(self):
        name = self.current()
        if self.window_.ask(t("collections.delete"), t("collections.delete_text", name=name), t("collections.delete")):
            self.change(lambda: catalog.delete_collection(self.library, name))

    def take_out(self):
        idents = [i.data(Qt.UserRole) for i in self.inside.selectedItems()]
        if idents:
            self.window_.pages["library"].collect(self.current(), idents, False)
