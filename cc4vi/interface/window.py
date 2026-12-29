"""The main window: navigation, background work and messages. Each section is a page of its own."""
import traceback

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QProgressBar, QPushButton, QStackedWidget, QVBoxLayout,
    QWidget)

from cc4vi import NAME, VERSION, paths, runners
from cc4vi.converter import catalog
from cc4vi.interface import theme
from cc4vi.interface.collections_page import CollectionsPage
from cc4vi.interface.components_page import ComponentsPage
from cc4vi.interface.game_page import GamePage
from cc4vi.interface.help_page import HelpPage
from cc4vi.interface.library_page import LibraryPage
from cc4vi.interface.settings_page import SettingsPage
from cc4vi.interface.widgets import label, set_tone
from cc4vi.localization import said, t

PAGES = (("library", LibraryPage), ("collections", CollectionsPage), ("game", GamePage),
         ("components", ComponentsPage), ("settings", SettingsPage), ("help", HelpPage))


class Signals(QObject):
    progress = Signal(str, int, int)
    done = Signal(object)
    failed = Signal(str)


class Job(QRunnable):
    """A background task. Expected errors arrive as text for the user."""

    def __init__(self, work):
        super().__init__()
        self.setAutoDelete(False)
        self.work, self.signals = work, Signals()

    def report(self, text, done=0, total=0):
        self.signals.progress.emit(text, done, total)

    def run(self):
        try:
            result = self.work(self.report)
        except (ValueError, OSError) as error:
            self.signals.failed.emit(str(error))
        except Exception as error:  # a fault of the program: it is written down so that it can be fixed
            with open(paths.ERROR_LOG, "a", encoding="utf-8") as log:
                log.write(traceback.format_exc() + "\n")
            self.signals.failed.emit(t("error.crash", kind=type(error).__name__, file=paths.ERROR_LOG.name))
        else:
            self.signals.done.emit(result)


class Window(QMainWindow):
    language_changed = Signal()

    def __init__(self, library=catalog.LIBRARY, start="library"):
        super().__init__()
        self.library, self.busy, self.jobs, self.blocking = library, 0, set(), []
        self.pool = QThreadPool(maxThreadCount=1)  # one at a time: Modmee and the mod use fixed folders
        self.setWindowTitle(NAME)
        room = self.screen().availableGeometry()
        self.setMinimumSize(min(1080, room.width()), min(640, room.height() - 40))
        self.resize(min(1440, room.width()), min(900, room.height() - 40))  # 40: the title bar
        self.setAcceptDrops(True)
        self.message, self.bar = QLabel(t("status.ready")), QProgressBar(textVisible=False)
        self.bar.setFixedWidth(220)
        self.bar.hide()
        self.statusBar().addWidget(self.message, 1)
        self.statusBar().addPermanentWidget(self.bar)
        self.statusBar().setSizeGripEnabled(False)
        self.stack, self.pages, self.nav = QStackedWidget(), {}, {}
        centre = QWidget()
        layout = QHBoxLayout(centre)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.build_side())
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(centre)
        for name, kind in PAGES:
            self.pages[name] = kind(self)
            self.stack.addWidget(self.pages[name])
        self.go(start)
        self.show_runner()

    def build_side(self):
        side = QWidget(objectName="side")
        side.setFixedWidth(204)
        layout = QVBoxLayout(side)
        layout.setContentsMargins(12, 18, 12, 14)
        layout.setSpacing(4)
        logo = QLabel(alignment=Qt.AlignCenter, accessibleName=NAME)
        logo.setPixmap(theme.logo(172, self.devicePixelRatioF()))
        layout.addWidget(logo)
        layout.addSpacing(18)
        group = QButtonGroup(self)
        for name, _ in PAGES:
            button = QPushButton(theme.icon(name, theme.SIDE_TEXT, theme.SIDE_TEXT), "  " + t(f"nav.{name}"), objectName="nav", checkable=True)
            button.clicked.connect(lambda _, n=name: self.go(n))
            group.addButton(button)
            self.nav[name] = button
            layout.addWidget(button)
        layout.addStretch()
        self.runner_name, self.runner_state = label("", "", True), label("", "caption", True)
        layout.addWidget(label(t("side.runner"), "caption"))
        layout.addWidget(self.runner_name)
        layout.addWidget(self.runner_state)
        layout.addSpacing(8)
        layout.addWidget(label(t("side.version", version=VERSION), "soft"))
        return side

    def go(self, name):
        self.nav[name].setChecked(True)
        self.nav[name].setFocus()
        self.stack.setCurrentWidget(self.pages[name])
        self.pages[name].opened()

    def show_runner(self):
        """The chosen runner, always in sight. Verified means seen working in game, never just present."""
        runner = runners.current()
        good = bool(runner and runner.programs)
        self.runner_name.setText(said(runner.adapter.name) if runner else t("side.no_runner"))
        verified = good and runner.adapter.verified
        self.runner_state.setText(t("runner.verified" if verified else "runner.unverified" if good else "runner.not_found"))
        set_tone(self.runner_state, "good" if verified else "warn" if good else "bad")

    def changed(self):
        """The library has changed: every page that shows it is brought up to date."""
        for page in self.pages.values():
            page.refresh()

    # ---- background work ----

    def heavy(self, *widgets):
        """Buttons that stay off while a long task is running."""
        self.blocking += widgets
        return widgets if len(widgets) > 1 else widgets[0]

    def run(self, text, work, done=None, block=False, look=False):
        """Does `work(report)` in the background. `block`: no other long task can be started meanwhile.

        `look`: it only reads, so a failure does not refresh the pages (that would start it again for ever).
        """
        job = Job(work)
        self.jobs.add(job)
        self.busy += 1
        self.message.setText(text)
        self.bar.setRange(0, 0)
        self.bar.show()
        if block:
            for widget in self.blocking:
                widget.setEnabled(False)

        def finish(message):
            self.jobs.discard(job)
            self.busy -= 1
            if not self.busy:
                self.bar.hide()
                self.message.setText(message)
            if block:
                for widget in self.blocking:
                    widget.setEnabled(True)

        def ready(result):
            finish(t("status.ready"))
            if done:
                done(result)

        def failed(error):
            finish(error.split("\n")[0])
            self.warn(t("dialog.failed"), error)
            if not look:
                self.changed()

        job.signals.progress.connect(self.advance)
        job.signals.done.connect(ready)
        job.signals.failed.connect(failed)
        self.pool.start(job)

    def advance(self, text, done, total):
        self.message.setText(text)
        self.bar.setRange(0, total)
        self.bar.setValue(done)

    # ---- messages ----

    def tell(self, title, text):
        QMessageBox.information(self, title, text)

    def warn(self, title, text):
        QMessageBox.warning(self, title, text)

    def ask(self, title, text, action):
        """A question whose button says what is going to happen."""
        box = QMessageBox(QMessageBox.Question, title, text, parent=self)
        good = box.addButton(action, QMessageBox.AcceptRole)
        box.addButton(t("button.cancel"), QMessageBox.RejectRole)
        box.setDefaultButton(good)
        box.exec()
        return box.clickedButton() is good

    # ---- files dropped on the window, and closing ----

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.go("library")
        self.pages["library"].bring_dropped([u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()])

    def closeEvent(self, event):
        if self.busy and not self.ask(t("dialog.quit"), t("dialog.quit_text"), t("button.wait_quit")):
            event.ignore()
            return
        self.pages["library"].keep_physique()
        self.setCursor(Qt.WaitCursor)
        self.pool.waitForDone()
        event.accept()
