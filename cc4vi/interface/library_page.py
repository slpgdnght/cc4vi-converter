"""Library: the imported garments, the 3D viewer and everything that can be changed in a garment."""
import copy
import json
import pathlib
import re

import numpy as np
from PIL import Image
from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGridLayout, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QPushButton, QRadioButton, QSlider, QSplitter, QTabWidget, QVBoxLayout, QWidget)

from cc4vi import localization, settings
from cc4vi.converter import bodies, catalog, engine, fitting, glb, naming, retouching
from cc4vi.interface.viewer import Viewer
from cc4vi.interface.widgets import button, column, label, page, row, scroll
from cc4vi.localization import t

# field, lowest, highest, steps per unit, how it is shown
SLIDERS = (("size", 0.7, 1.4, 100, lambda v: f"{v:.0%}"),
           ("width", 0.7, 1.4, 100, lambda v: f"{v:.0%}"),
           ("depth", 0.7, 1.4, 100, lambda v: f"{v:.0%}"),
           ("length", 0.7, 1.4, 100, lambda v: f"{v:.0%}"),
           ("up", -0.15, 0.15, 200, lambda v: f"{v * 100:+.1f} cm"),
           ("front", -0.15, 0.15, 200, lambda v: f"{v * 100:+.1f} cm"),
           ("side", -0.15, 0.15, 200, lambda v: f"{v * 100:+.1f} cm"),
           ("tilt", -20, 20, 1, lambda v: f"{v:+.0f}°"),
           ("room", 0, 30, 1, lambda v: f"{v:.0f} mm"),
           ("waist", 0, 0.06, 200, lambda v: f"{v * 100:.1f} cm"))
PEOPLE = (("Jason", "jason"), ("Lucia", "lucia"))


class LibraryPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_, self.library, self.run = window, window.library, window.run
        self.row, self.rows, self.groups, self.in_mod, self.fitted = None, [], [], set(), None
        self.filling, self.number = False, 0
        self.sheet = self.shown = self.moves = None  # garment being retouched, how it looks and how the physique moves it
        self.body_moves = {}
        self.delay = QTimer(self, singleShot=True, interval=500)
        self.delay.timeout.connect(self.fit)
        heavy = window.heavy(button(t("library.import_files"), self.import_files, True, "add"),
                             button(t("library.import_folder"), self.import_folder, icon="folder"),
                             button(t("library.fit_pending"), self.fit_pending, tip=t("library.fit_pending_tip")))
        more = QPushButton(t("button.more"))
        menu = QMenu(more)
        menu.addAction(t("library.report"), lambda: self.open_file("report.csv"))
        menu.addAction(t("library.gallery"), lambda: self.open_file("gallery.html"))
        more.setMenu(menu)
        own, layout = page(t("nav.library"), t("library.about"), *heavy, more)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(own)
        split = QSplitter(handleWidth=10, childrenCollapsible=False)
        for part, width in ((self.build_list(), 290), (self.build_view(), 560), (self.build_panel(), 390)):
            split.addWidget(part)
        split.setSizes([290, 560, 390])
        split.setStretchFactor(1, 1)
        layout.addWidget(split, 1)
        self.refresh()

    def opened(self):
        pass

    # ---- parts of the page ----

    def build_list(self):
        self.search = QLineEdit(placeholderText=t("library.search"), clearButtonEnabled=True)
        self.by_category, self.by_person, self.by_state, self.by_group = (QComboBox() for _ in range(4))
        self.by_category.addItem(t("filter.categories"), None)
        for kind in naming.CATEGORIES:
            self.by_category.addItem(t(f"category.{kind}"), kind)
        self.by_person.addItem(t("filter.people"), None)
        for name, who in PEOPLE:
            self.by_person.addItem(name, who)
        self.by_state.addItem(t("filter.states"), None)
        for state in (*catalog.STATES, "in_mod"):
            self.by_state.addItem(t(f"state.{state}"), state)
        grid = QGridLayout()
        for number, box in enumerate((self.by_category, self.by_person, self.by_state, self.by_group)):
            box.setMinimumWidth(90)
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            grid.addWidget(box, number // 2, number % 2)
            box.currentIndexChanged.connect(self.fill)
        self.list = QListWidget(iconSize=QSize(68, 68), wordWrap=True)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.group_menu)
        self.list.currentItemChanged.connect(self.select)
        self.search.textChanged.connect(self.fill)
        self.count = label("", "soft", True)
        box = column(self.search, grid, self.list, self.count, kind="column", margin=12)
        box.setMinimumWidth(240)
        return box

    def build_view(self):
        self.title, self.about = label(t("library.choose"), "title"), label("", "soft", True)
        self.viewer = Viewer()
        self.viewer.pressed.connect(self.stroke_start)
        self.viewer.dragged.connect(self.stroke_move)
        self.viewer.released.connect(self.stroke_end)
        self.show_original, self.show_fitted = (
            QPushButton(t(f"viewer.{n}"), objectName="segment", checkable=True) for n in ("original", "fitted"))
        self.show_fitted.setChecked(True)
        group = QButtonGroup(self)
        group.addButton(self.show_original)
        group.addButton(self.show_fitted)
        self.show_fitted.toggled.connect(lambda: self.draw())
        self.body = QCheckBox(t("viewer.body"), checked=True)
        self.body.toggled.connect(self.toggle_body)
        box = column(self.title, self.about, self.viewer, row(self.show_original, self.show_fitted, self.body, None, button(
            t("viewer.centre"), self.viewer.home)), label(t("viewer.hint"), "soft", True), kind="column", margin=12)
        box.layout().setStretch(2, 1)
        return box

    def build_panel(self):
        self.person = QComboBox()
        for name, who in PEOPLE:
            self.person.addItem(name, who)
        self.person.currentIndexChanged.connect(lambda: self.filling or self.load_person())
        self.fit_button = button(t("fit.button"), self.fit, True)
        self.tabs = QTabWidget()
        self.tabs.setUsesScrollButtons(False)
        for name, part in (("colours", self.build_colours()), ("fit", self.build_fit()), ("retouch", self.build_retouch()),
                           ("physique", self.build_physique()), ("details", self.build_details())):
            self.tabs.addTab(scroll(part), t(f"tab.{name}"))
        self.tabs.currentChanged.connect(self.change_tab)
        line = row(label(t("fit.for"), "soft"), self.person, self.fit_button)
        line.setStretch(1, 1)
        self.panel = column(line, self.tabs, kind="column", margin=12)
        self.panel.setMinimumWidth(350)
        self.panel.setEnabled(False)
        return self.panel

    def build_colours(self):
        self.variants = QListWidget(iconSize=QSize(88, 88), viewMode=QListWidget.IconMode,
                                    resizeMode=QListWidget.Adjust, movement=QListWidget.Static, spacing=4)
        self.variants.currentItemChanged.connect(lambda item: item and self.show_variant(item.data(Qt.UserRole)))
        self.variants.itemChanged.connect(self.mark)
        return column(label(t("colours.hint"), "soft", True), self.variants,
                      row(button(t("colours.all"), lambda: self.mark_all(True)),
                          button(t("colours.none"), lambda: self.mark_all(False))), margin=4)

    def slider(self, low, high, shown, value=0):
        """A slider and the label that says its value."""
        out, text = QSlider(Qt.Horizontal, minimum=low, maximum=high, value=value), label(shown(value))
        text.setMinimumWidth(58)
        text.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        out.valueChanged.connect(lambda n: text.setText(shown(n)))
        out.wheelEvent = lambda event: event.ignore()  # the wheel scrolls the page instead of changing values
        line = row(out, text)
        line.setStretch(0, 1)
        return out, line

    def build_fit(self):
        form, self.sliders = QFormLayout(), {}
        form.setVerticalSpacing(11)
        for field, low, high, steps, shown in SLIDERS:
            slider, line = self.slider(round(low * steps), round(high * steps), lambda n, s=steps, f=shown: f(n / s))
            slider.valueChanged.connect(self.adjusting)
            form.addRow(t(f"fit.{field}"), line)
            self.sliders[field] = slider, steps
        self.notes = label("", "soft", True)
        self.under = QComboBox(toolTip=t("fit.body_tip"))
        self.under.activated.connect(self.keep_body_setting)
        form.addRow(t("fit.body"), self.under)
        return column(form, button(t("fit.reset"), self.reset_sliders), self.notes, None, margin=4)

    def keep_body_setting(self):
        if not self.filling and self.row:
            engine.set_body_setting(self.library, self.row["id"], self.who(), self.under.currentData())
            self.row = engine.garment(self.library, self.row["id"])

    def build_retouch(self):
        self.tool, grid, self.tool_hint = QButtonGroup(self), QGridLayout(), label("", "soft", True)
        for number, name in enumerate(retouching.TOOLS):
            choice = QPushButton(t(f"tool.{name}"), objectName="segment", checkable=True)
            self.tool.addButton(choice, number)
            grid.addWidget(choice, number // 2, number % 2)
        self.tool.idToggled.connect(
            lambda number, on: on and self.tool_hint.setText(t(f"tool.{retouching.TOOLS[number]}_hint")))
        self.tool.button(0).setChecked(True)
        self.radius, radius_line = self.slider(1, 20, lambda n: f"{n} cm", 6)
        self.force, force_line = self.slider(1, 10, str, 4)
        self.radius.valueChanged.connect(self.change_tab)
        self.both = QCheckBox(t("retouch.both"))
        form = QFormLayout()
        form.addRow(t("retouch.brush"), radius_line)
        form.addRow(t("retouch.force"), force_line)
        return column(label(t("retouch.help"), "soft", True), grid, self.tool_hint, form, self.both,
                      row(button(t("button.undo"), lambda: self.change_sheet(lambda: self.sheet.undo()), icon="undo"),
                          button(t("retouch.clear"), lambda: self.change_sheet(lambda: self.sheet.clear()))), None, margin=4)

    def build_physique(self):
        parts, self.shape_sliders = [label(t("physique.help"), "soft", True)], {}
        for group, zones in bodies.ZONES.items():
            form = QFormLayout()
            for key, name in ((group, f"physique.{group}"), *((f"{group}/{z}", f"zone.{z}") for z in zones)):
                slider, line = self.slider(-100, 100, lambda n: f"{n:+d}" if n else "0")
                slider.valueChanged.connect(self.change_physique)
                form.addRow(label(t(name), "" if key == group else "soft"), line)
                self.shape_sliders[key] = slider
            parts.append(form)
        self.save_shape = QTimer(self, singleShot=True, interval=600)
        self.save_shape.timeout.connect(self.keep_physique)
        return column(*parts, button(t("physique.reset"), lambda: self.set_physique({}, True)), None, margin=4, gap=12)

    def build_details(self):
        self.name, self.note, self.category, self.state = QLineEdit(), QLineEdit(), QComboBox(), QComboBox()
        for kind in naming.CATEGORIES:
            self.category.addItem(t(f"category.{kind}"), kind)
        for state in catalog.STATES:
            self.state.addItem(t(f"state.{state}"), state)
        self.facts = label("", "soft", True)
        self.facts.setTextInteractionFlags(Qt.TextSelectableByMouse)
        form = QFormLayout()
        for name, part in (("name", self.name), ("category", self.category), ("state", self.state), ("note", self.note)):
            form.addRow(t(f"column.{name}"), part)
        return column(form, button(t("details.save"), self.save_details), self.facts, None, margin=4)

    # ---- library ----

    def refresh(self):
        with catalog.connect(self.library) as base:
            self.rows = catalog.garments_of(base)
        self.in_mod = {(c["garment"], c["who"]) for c in engine.chosen(self.library)}
        self.groups = catalog.collections_of(self.library)
        keep = self.by_group.currentData()
        self.by_group.blockSignals(True)
        self.by_group.clear()
        self.by_group.addItem(t("filter.collections"), None)
        for group in self.groups:
            self.by_group.addItem(group["name"] if group["active"] else t("collections.off", name=group["name"]), group["name"])
        self.by_group.setCurrentIndex(max(0, self.by_group.findData(keep)))
        self.by_group.blockSignals(False)
        self.fill()

    def fill(self):
        words, kind = self.search.text().lower().strip(), self.by_category.currentData()
        person, state = self.by_person.currentData(), self.by_state.currentData()
        keep = self.row["id"] if self.row else None
        used = {ident for ident, _ in self.in_mod}
        members = next((g["garments"] for g in self.groups if g["name"] == self.by_group.currentData()), None)
        self.list.blockSignals(True)
        self.list.clear()
        current = None
        for garment in self.rows:
            if ((kind and garment["category"] != kind)
                    or (person and person not in garment["characters"].lower())
                    or (state == "in_mod" and garment["id"] not in used)
                    or (members is not None and garment["id"] not in members)
                    or (state in catalog.STATES and garment["state"] != state)
                    or words not in " ".join((garment["name"], garment["creator"], garment["original"])).lower()):
                continue
            shown = json.loads(garment["shown"])
            picture = self.library / "garments" / garment["id"] / f"{shown[0]:02d}.jpg" if shown else ""
            item = QListWidgetItem(QIcon(str(picture)), f"{garment['name']}\n{garment['characters']} · "
                                   f"{t('count.colours', count=garment['variants'])}\n{t('state.' + garment['state'])}")
            item.setData(Qt.UserRole, garment["id"])
            self.list.addItem(item)
            if garment["id"] == keep:
                current = item
        if current:
            self.list.setCurrentItem(current)
        self.list.blockSignals(False)
        self.count.setText(t("library.count", shown=self.list.count(), total=len(self.rows)) if self.rows
                           else t("library.empty"))

    # ---- collections ----

    def group_menu(self, place):
        idents = [item.data(Qt.UserRole) for item in self.list.selectedItems()]
        if not idents:
            return
        menu = QMenu(self)
        menu.addSection(t("nav.collections"))
        for group in self.groups:
            inside = set(idents) <= group["garments"]
            action = menu.addAction(group["name"])
            action.setCheckable(True)
            action.setChecked(inside)
            action.triggered.connect(lambda _, n=group["name"], i=inside: self.collect(n, idents, not i))
        menu.addSeparator()
        menu.addAction(t("collections.new"), lambda: self.window_.pages["collections"].new(idents))
        menu.exec(self.list.mapToGlobal(place))

    def collect(self, name, idents, inside):
        catalog.collect(self.library, name, idents, inside)
        self.window_.changed()
        self.window_.message.setText(t("collections.added" if inside else "collections.taken_out",
                                       count=len(idents), name=name))

    # ---- importing ----

    def import_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, t("library.pick_files"), "", "The Sims 4 (*.package)")
        self.bring(files)

    def import_folder(self):
        folder = QFileDialog.getExistingDirectory(self, t("library.pick_folder"))
        self.bring([folder] if folder else [])

    def bring_dropped(self, files):
        self.bring([f for f in files if f.lower().endswith(".package") or pathlib.Path(f).is_dir()])

    def bring(self, sources):
        if not sources:
            return
        sources, warnings = [pathlib.Path(s) for s in sources], []

        def work(report):
            def told(text, done, total, warning):
                if warning:
                    warnings.append(text)
                report(text, done, total)
            return catalog.import_all(sources, self.library, told)

        def done(counts):
            self.window_.changed()
            text = t("library.imported", total=counts[0], fresh=counts[1])
            if warnings:
                text += "\n\n" + t("library.warnings") + "\n" + "\n".join(warnings[:12])
            if len(warnings) > 12:
                text += "\n" + t("library.more_warnings", count=len(warnings) - 12)
            self.window_.tell(t("library.import_done"), text)

        self.run(t("progress.importing"), work, done, True)

    # ---- chosen garment ----

    def select(self, item):
        if not item:
            return
        self.delay.stop()
        self.row = garment = next(r for r in self.rows if r["id"] == item.data(Qt.UserRole))
        self.panel.setEnabled(True)
        self.filling = True
        people = garment["characters"].lower().split("/")
        wanted = next((p for i, p in sorted(self.in_mod) if i == garment["id"]), people[0] or "jason")
        self.person.setCurrentIndex(max(0, self.person.findData(wanted)))
        self.name.setText(garment["name"])
        self.category.setCurrentIndex(self.category.findData(garment["category"]))
        self.state.setCurrentIndex(self.state.findData(garment["state"]))
        self.note.setText(garment["note"] or "")
        self.facts.setText("\n".join(f"{t('column.' + key)}: {value}" for key, value in (
            ("original", garment["original"]), ("creator", garment["creator"] or t("gallery.unknown")),
            ("characters", garment["characters"]), ("triangles", garment["triangles"]), ("texture", garment["texture"]),
            ("file", garment["file"]))))
        self.filling = False
        self.number = (json.loads(garment["shown"]) or [0])[0]
        self.load_person()

    def who(self):
        return self.person.currentData()

    def tell_about(self, blocked=""):
        self.about.setText(" · ".join(filter(None, (
            t("category." + self.row["category"]), t("state." + self.row["state"]),
            localization.read(self.row["detail"]), blocked))))

    def load_person(self):
        """What depends on the character: adjustments, ticked colours and model."""
        garment, who = self.row, self.who()
        self.filling = True
        self.title.setText(garment["name"])
        try:
            engine.check_place(garment, who)
            blocked = ""
        except ValueError as error:
            blocked = str(error)
        self.tell_about(blocked)
        self.set_sliders(engine.adjust_of(garment, who))
        choices = engine.body_choices(garment, who)
        self.under.clear()
        for choice in choices or ("auto",):
            self.under.addItem(t(f"fit.body_{choice}"), choice)
        self.under.setCurrentIndex(max(self.under.findData(engine.body_setting(garment, who)), 0))
        self.under.setEnabled(bool(choices))
        self.set_physique(settings.load()["physique"].get(who, {}))
        self.sliders["waist"][0].setEnabled(engine.KINDS.get(garment["body"]) == "top")
        marked = {c["variant"] for c in engine.chosen(self.library) if c["garment"] == garment["id"] and c["who"] == who}
        self.variants.clear()
        for number in json.loads(garment["shown"]):
            item = QListWidgetItem(QIcon(str(self.library / "garments" / garment["id"] / f"{number:02d}.jpg")), str(number))
            item.setData(Qt.UserRole, number)
            if not blocked:
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Checked if number in marked else Qt.Unchecked)
            self.variants.addItem(item)
        self.filling = False
        self.fitted = self.sheet = None
        self.notes.clear()
        self.viewer.clear()
        self.viewer.home()
        if engine.is_fitted(self.library, garment["id"], who):
            self.fit()
        elif self.show_fitted.isChecked():
            self.show_original.setChecked(True)  # calls draw
        else:
            self.draw()

    def draw(self):
        """Puts in the viewer the model that corresponds, with the chosen colour."""
        if not self.row or not self.number:
            return
        if self.show_fitted.isChecked():
            if self.fitted:
                self.show_cloth()
                self.viewer.show_model(self.shown, self.sheet.normal, self.fitted.uv, self.sheet.faces, self.person_shape())
                self.show_variant(self.number)
            else:
                self.fit()
            return
        garment = self.row

        def done(model):
            if self.row and self.row["id"] == garment["id"] and self.show_original.isChecked():
                self.viewer.show_model(*model[:4])
                self.show_variant(self.number)

        self.run(t("progress.opening"), lambda _: glb.read(engine.original(self.library, garment).read_bytes()), done)

    def person_shape(self):
        """The real body with the chosen physique. Without it, Modmee's simple one."""
        who = self.who()
        body = bodies.load(who)
        if body is None:
            return self.fitted.body
        if who not in self.body_moves:
            self.body_moves[who] = bodies.pushes(body, body.position, body.bone, body.weight)
        return bodies.reshape(body.position, self.body_moves[who], self.physique()), body.faces

    def show_cloth(self, draw=False):
        """Where each point of the garment is seen: fit, physique and retouching."""
        base, body = self.sheet.base, bodies.load(self.who())
        if self.moves is None:
            self.moves = bodies.pushes(body, base.position, base.bone, base.weight) if body else {}
        self.shown = ((bodies.reshape(base.position, self.moves, self.physique()) if self.moves else base.position)
                      + self.sheet.offset[self.sheet.group])
        if draw:
            self.viewer.show_cloth(self.shown, self.sheet.normal, base.uv, self.sheet.faces)

    # ---- physique ----

    def physique(self):
        return {key: slider.value() / 100 for key, slider in self.shape_sliders.items() if slider.value()}

    def set_physique(self, values, keep=False):
        before, self.filling = self.filling, True
        for key, slider in self.shape_sliders.items():
            slider.setValue(round(values.get(key, 0) * 100))
        self.filling = before
        if keep:
            self.change_physique()

    def change_physique(self):
        if self.filling or not self.row:
            return
        self.save_shape.start()
        if self.fitted and self.show_fitted.isChecked():
            self.show_cloth(True)
            self.viewer.show_person(self.person_shape())

    def keep_physique(self):
        if self.row:
            kept = settings.load()["physique"]
            if kept.get(self.who(), {}) != self.physique():
                settings.change(physique=kept | {self.who(): self.physique()})

    # ---- retouching ----

    def change_tab(self, *_):
        on = self.tabs.currentIndex() == 2
        self.viewer.set_brush(self.radius.value() / 100 if on else 0)
        if on and self.row and not self.show_fitted.isChecked():
            self.show_fitted.setChecked(True)

    def stroke_start(self, place, face):
        if not self.sheet or not self.show_fitted.isChecked():
            return
        self.sheet.remember()
        corners = self.shown[self.sheet.faces[face]]
        out = np.cross(corners[1] - corners[0], corners[2] - corners[0])
        out /= max(np.linalg.norm(out), 1e-12)
        self.way = out if out @ self.viewer.ray(self.viewer.mouse)[1] < 0 else -out
        self.held = self.touches(place)
        name = retouching.TOOLS[self.tool.checkedId()]
        if name == "erase_piece":
            self.cut(lambda: self.sheet.erase_piece(self.sheet.face_at(face)))
        elif name != "move":
            self.stroke_move(place, None)

    def touches(self, place):
        """What the brush touches and, if asked, the same on the other side of the body."""
        radius = self.radius.value() / 100
        here = self.sheet.reach(self.shown, place, radius)
        if not self.both.isChecked():
            return ((here, np.ones(3)),)
        there = self.sheet.reach(self.shown, place * (-1, 1, 1), radius)
        share = np.maximum(here + there, 1)
        return (here / share, np.ones(3)), (there / share, np.array((-1.0, 1, 1)))

    def cut(self, work):
        try:
            work()
        except ValueError as error:
            self.window_.message.setText(str(error))

    def stroke_move(self, place, step):
        if not self.sheet or not self.sheet.steps or not self.show_fitted.isChecked():
            return
        name, force, radius = retouching.TOOLS[self.tool.checkedId()], self.force.value() / 10, self.radius.value() / 100
        if name == "move":
            for touch, side in self.held:
                self.sheet.push(touch, step * side)
        elif place is None or name == "erase_piece":
            return
        elif name == "erase":
            sides = (1, -1) if self.both.isChecked() else (1,)
            self.cut(lambda: [self.sheet.erase(self.shown, place * (side, 1, 1), radius) for side in sides])
        else:
            for touch, side in self.touches(place):
                if name == "smooth":
                    self.sheet.smooth(touch * force)
                else:
                    self.sheet.push(touch, self.way * side * radius * 0.08 * force * (1 if name == "inflate" else -1))
        self.show_cloth(True)

    def stroke_end(self):
        if self.sheet and self.show_fitted.isChecked():
            self.show_cloth(True)
            garment, who, work = self.row, self.who(), copy.copy(self.sheet)
            self.run(t("progress.retouch"), lambda _: engine.retouch(self.library, garment["id"], who, work))

    def change_sheet(self, work):
        if self.sheet:
            work()
            self.stroke_end()

    # ---- viewer ----

    def show_variant(self, number):
        if self.filling:
            return
        self.number, garment, who, fitted = number, self.row, self.who(), self.show_fitted.isChecked()
        if fitted and not self.fitted:
            return

        def work(_):
            if fitted:
                return Image.open(engine.variant_picture(self.library, garment["id"], who, number)).convert("RGBA")
            return engine.variant_texture(garment, number).convert("RGBA")

        def done(image):
            now = self.row["id"], self.who(), self.number, self.show_fitted.isChecked()
            if now == (garment["id"], who, number, fitted):
                self.viewer.paint_with(image)

        self.run(t("progress.colour"), work, done)

    def toggle_body(self, on):
        self.viewer.show_body = on
        self.viewer.update()

    # ---- fit ----

    def set_sliders(self, adjust):
        before, self.filling = self.filling, True
        for field, (slider, steps) in self.sliders.items():
            slider.setValue(round(getattr(adjust, field) * steps))
            slider.valueChanged.emit(slider.value())
        self.filling = before

    def sliders_value(self):
        values = {field: slider.value() / steps for field, (slider, steps) in self.sliders.items()}
        return fitting.Adjust(**values | {"room": round(values["room"])})

    def reset_sliders(self):
        self.set_sliders(fitting.Adjust())
        self.fit()

    def adjusting(self):
        if self.filling or not self.row:
            return
        if self.fitted and self.show_fitted.isChecked():
            old, new = engine.adjust_of(self.row, self.who()), self.sliders_value()
            size = new.size / old.size
            self.viewer.preview((size * new.width / old.width, size * new.length / old.length, size * new.depth / old.depth),
                                (new.side - old.side, new.up - old.up, new.front - old.front))
        self.delay.start()

    def fit(self):
        self.delay.stop()
        if not self.row:
            return
        garment, who, adjust = self.row, self.who(), self.sliders_value()

        def work(_):
            return *engine.fit(self.library, garment["id"], who, adjust), engine.sheet(self.library, garment["id"], who)

        def done(result):
            self.window_.changed()
            if (self.row["id"], self.who()) != (garment["id"], who):
                return
            self.row = next(r for r in self.rows if r["id"] == garment["id"])
            self.state.setCurrentIndex(self.state.findData(self.row["state"]))
            self.tell_about()
            self.fitted, _, notes, self.sheet = result
            self.moves = None
            shows = any(re.search(r"\d+ (places still open|points stay inside)", n) for n in notes)
            self.notes.setText(t("fit.skin" if shows else "fit.no_skin")
                               + ("" if self.fitted.real_body else "\n" + t("fit.rough_body")))
            if self.show_fitted.isChecked():
                self.draw()
            else:
                self.show_fitted.setChecked(True)

        self.run(t("progress.fitting", name=garment["name"], who=who.title()), work, done)

    def fit_pending(self):
        pending = [r for r in self.rows if r["state"] == "pending"]
        if not pending:
            self.window_.tell(t("library.fit_pending"), t("library.none_pending"))
            return

        def work(report):
            wrong = []
            for number, garment in enumerate(pending, 1):
                who = garment["characters"].lower().split("/")[0]
                report(t("progress.fitting", name=garment["name"], who=who.title()), number, len(pending))
                try:
                    engine.fit(self.library, garment["id"], who)
                except ValueError as error:
                    wrong.append(f"{garment['name']}: {error}")
            return wrong

        def done(wrong):
            self.window_.changed()
            self.window_.tell(t("library.fit_pending"), t("library.fitted", count=len(pending) - len(wrong))
                              + ("\n\n" + t("library.not_fitted") + "\n" + "\n".join(wrong[:12]) if wrong else ""))

        self.run(t("library.fit_pending"), work, done, True)

    # ---- colours and details ----

    def mark(self):
        if self.filling or not self.row:
            return
        numbers = [self.variants.item(i).data(Qt.UserRole) for i in range(self.variants.count())
                   if self.variants.item(i).checkState() == Qt.Checked]
        try:
            engine.choose(self.library, self.row["id"], self.who(), numbers)
        except ValueError as error:
            self.window_.warn(t("dialog.failed"), str(error))
        chosen = engine.chosen(self.library)
        self.in_mod = {(c["garment"], c["who"]) for c in chosen}
        self.window_.message.setText(t("colours.chosen", count=len(chosen)))

    def mark_all(self, on):
        self.filling = True
        for i in range(self.variants.count()):
            item = self.variants.item(i)
            if item.flags() & Qt.ItemIsUserCheckable:
                item.setCheckState(Qt.Checked if on else Qt.Unchecked)
        self.filling = False
        self.mark()

    def save_details(self):
        new = {"name": self.name.text().strip(), "category": self.category.currentData(),
               "state": self.state.currentData(), "note": self.note.text().strip()}
        changed = {k: v for k, v in new.items() if v != (self.row[k] or "")}
        if not changed:
            return
        try:
            catalog.edit(self.library, self.row["id"], **changed)
        except ValueError as error:
            self.window_.warn(t("dialog.failed"), str(error))
            return
        self.window_.changed()
        self.select(self.list.currentItem())
        self.window_.message.setText(t("details.saved"))

    def open_file(self, name):
        file = self.library / name
        if not file.is_file():
            with catalog.connect(self.library) as base:
                catalog.publish(base, self.library)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(file)))
