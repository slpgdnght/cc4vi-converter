"""Settings: language, runner and game folder."""
import pathlib

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QButtonGroup, QComboBox, QFileDialog, QRadioButton, QVBoxLayout, QWidget

from cc4vi import VERSION, localization, paths, runners, settings
from cc4vi.components import updates
from cc4vi.converter import catalog
from cc4vi.interface.widgets import button, card, clear, column, label, page, row, scroll
from cc4vi.localization import said, t


class SettingsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        own, layout = page(t("nav.settings"), t("settings.about"))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(own)
        self.languages = QComboBox()
        for code, name in localization.languages().items():
            self.languages.addItem(name, code)
        self.languages.setCurrentIndex(self.languages.findData(localization.current()))
        self.languages.currentIndexChanged.connect(self.change_language)
        self.game, self.runners_ = label("", wrap=True), column(gap=12)
        choose, detect = window.heavy(button(t("button.choose_folder"), self.choose_game),
                                      button(t("settings.detect"), self.detect))
        game_line, runner_line = row(self.game, choose), row(label(t("settings.runner_about"), "soft", True), detect)
        game_line.setStretch(0, 1)
        runner_line.setStretch(0, 1)
        data_line = row(label(str(paths.DATA), wrap=True), button(t("storage.open"), self.open_data))
        data_line.setStretch(0, 1)
        if paths.DATA_CAN_CHANGE:
            data_line.addWidget(window.heavy(button(t("button.choose_folder"), self.choose_data)))
        self.version = label(t("updates.this", version=VERSION), wrap=True)
        version_line = row(self.version, window.heavy(button(t("updates.check"), self.look_for_update)))
        version_line.setStretch(0, 1)
        layout.addWidget(scroll(column(
            card(label(t("settings.language"), "title"), row(window.heavy(self.languages), None)),
            card(label(t("settings.game"), "title"), label(t("settings.game_about"), "soft", True), game_line),
            card(label(t("settings.runner"), "title"), runner_line, self.runners_),
            card(label(t("storage.title"), "title"), label(t("storage.about"), "soft", True), data_line),
            card(label(t("updates.title"), "title"), label(t("updates.about"), "soft", True), version_line), None,
            gap=12)), 1)
        self.show_runners()

    def opened(self):
        self.show_runners()

    def refresh(self):
        pass

    def look_for_update(self):
        self.window_.run(t("updates.checking"), lambda _: updates.newer(), self.offer_update, True)

    def offer_update(self, release):
        if not release:
            self.version.setText(t("updates.up_to_date", version=VERSION))
            return
        self.version.setText(t("updates.found", version=release.version, current=VERSION))
        if not updates.installed():
            if self.window_.ask(t("updates.title"), t("updates.open_page", version=release.version), t("updates.open")):
                QDesktopServices.openUrl(QUrl(updates.PAGE))
        elif self.window_.ask(t("updates.title"), t("updates.confirm", version=release.version), t("updates.install")):
            self.window_.run(t("updates.title"), lambda report: updates.start_installer(release, report),
                             lambda _: self.window_.close(), True)

    def change_language(self):
        """The whole window is built again in the new language."""
        if self.window_.busy:  # never while something is running
            self.languages.blockSignals(True)
            self.languages.setCurrentIndex(self.languages.findData(localization.current()))
            self.languages.blockSignals(False)
            self.window_.tell(t("settings.language"), t("settings.busy"))
            return
        code = self.languages.currentData()
        settings.change(language=code)
        localization.use(code)
        with catalog.connect(self.window_.library) as base:  # the report and the gallery, too
            catalog.publish(base, self.window_.library)
        self.window_.language_changed.emit()

    def choose_game(self):
        folder = QFileDialog.getExistingDirectory(self, t("settings.pick_game"), settings.load()["game_folder"])
        if not folder:
            return
        if not runners.is_game(folder):
            self.window_.warn(t("settings.game"), t("error.no_game_at", folder=folder))
            return
        settings.change(game_folder=folder)
        self.after()

    def open_data(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.DATA)))

    def choose_data(self):
        """Uses another library, or starts one in an empty folder. The one in use stays where it is."""
        folder = QFileDialog.getExistingDirectory(self, t("storage.pick"), str(paths.DATA))
        if not folder:
            return
        folder = pathlib.Path(folder)
        if not paths.is_data(folder) and paths.is_data(folder / "data"):
            folder /= "data"
        if not paths.is_data(folder) and any(folder.iterdir()):
            self.window_.warn(t("storage.title"), t("storage.not_one", folder=str(folder)))
        elif folder != paths.DATA and self.window_.ask(t("storage.title"), t("storage.change", folder=str(folder)), t("storage.change_quit")):
            paths.choose_data(folder)
            self.window_.close()

    def show_runners(self):
        config = settings.load()
        self.game.setText(config["game_folder"] or t("settings.no_game"))
        current = runners.current(config)
        found = {}
        for runner in runners.detect():
            found.setdefault(runner.adapter.id, []).append(runner.folder)
        clear(self.runners_.layout())
        self.group = QButtonGroup(self)
        for ident, adapter in runners.ADAPTERS.items():
            chosen = config["runner_folders"].get(ident)
            folder = chosen or (str(found[ident][0]) if ident in found else "")
            choice = QRadioButton(said(adapter.name))
            choice.setChecked(bool(current) and current.adapter.id == ident)
            choice.setEnabled(bool(folder))
            choice.clicked.connect(lambda _, i=ident: self.choose(i))
            self.group.addButton(choice)
            tone, state = (("good", "runner.verified") if adapter.verified else ("warn", "runner.unverified"))
            line = [choice, label(t(state), "badge", tone=tone), None]
            if chosen:
                line.append(button(t("settings.automatic"), lambda i=ident: self.choose(i, "")))
            line.append(button(t("button.choose_folder"), lambda i=ident: self.point(i)))
            where = label(folder + ("" if chosen or not folder else f"  ({t('settings.detected')})")
                          or t("settings.not_detected"), "soft", True)
            notes = [label(t(n), wrap=True, tone="warn") for n in (adapter.notes(runners.pathlib.Path(folder)) if folder else ())]
            self.runners_.layout().addWidget(column(row(*line), where, *notes, gap=3))

    def detect(self):
        self.show_runners()
        self.window_.show_runner()
        self.window_.message.setText(t("settings.detected_count", count=len(runners.detect())))

    def point(self, ident):
        folder = QFileDialog.getExistingDirectory(self, t("settings.pick_runner"),
                                                  settings.load()["runner_folders"].get(ident, ""))
        if folder:
            self.choose(ident, folder)

    def choose(self, ident, folder=None):
        try:
            runners.choose(ident, folder)
        except ValueError as error:
            self.window_.warn(t("settings.runner"), str(error))
        self.after()

    def after(self):
        self.show_runners()
        self.window_.show_runner()
        self.window_.changed()
