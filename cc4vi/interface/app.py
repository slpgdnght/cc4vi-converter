"""Starts the program."""
import ctypes
import sys
import traceback

from PySide6.QtGui import QIcon, QSurfaceFormat
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from cc4vi import NAME, localization, migration, paths, settings
from cc4vi.interface import theme
from cc4vi.localization import t


class App:
    """Keeps the window, and builds it again when the language changes."""

    def __init__(self):
        self.window = None

    def open(self, start="library", like=None):
        from cc4vi.interface.window import Window  # after migrating: the pages read the library
        old, self.window = self.window, Window(start=start)
        self.window.language_changed.connect(lambda: self.open("settings", self.window))
        if like:
            self.window.setGeometry(like.geometry())
        self.window.showMaximized() if like and like.isMaximized() else self.window.show()
        if old:
            old.close()
            old.deleteLater()


def only_one():
    """Whether this is the only window open. The installer looks for the same name before updating."""
    if sys.platform != "win32":
        return True
    system = ctypes.WinDLL("kernel32", use_last_error=True)
    system.CreateMutexW(None, False, "CC4VI.Converter")  # Windows frees it when the program ends
    return ctypes.get_last_error() != 183  # it already exists


def data_is_there():
    """The chosen data folder may be on a drive that is not connected: an empty library must not be shown instead."""
    if not paths.DATA_CAN_CHANGE or paths.DATA.is_dir() or not paths.CHOICE.is_file():
        return True
    box = QMessageBox(QMessageBox.Warning, NAME, t("storage.lost", folder=str(paths.DATA)))
    other = box.addButton(t("button.choose_folder"), QMessageBox.AcceptRole)
    box.addButton(t("button.quit"), QMessageBox.RejectRole)
    box.exec()
    if box.clickedButton() is other:
        folder = QFileDialog.getExistingDirectory(None, t("storage.pick"))
        if folder:
            paths.choose_data(folder)
            QMessageBox.information(None, NAME, t("storage.again"))
    return False


def main():
    form = QSurfaceFormat()
    form.setDepthBufferSize(24)
    form.setSamples(4)
    QSurfaceFormat.setDefaultFormat(form)
    if sys.platform == "win32":  # otherwise the taskbar shows Python's icon
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CC4VI.Converter")
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(theme.BRAND / "icon.ico")))
    app.setApplicationName(NAME)
    app.setQuitOnLastWindowClosed(True)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.style())
    try:
        if not paths.FROZEN and paths.DATA == paths.ROOT / "data":
            migration.migrate()
            migration.gather()
        localization.use(settings.load()["language"])
        if not only_one():
            QMessageBox.information(None, NAME, t("error.already_open"))
            return 0
        if not data_is_there():
            return 0
        paths.DATA.mkdir(parents=True, exist_ok=True)
        holder = App()
        holder.open()
    except Exception as error:
        try:
            paths.DATA.mkdir(parents=True, exist_ok=True)
            with open(paths.ERROR_LOG, "a", encoding="utf-8") as log:
                log.write(traceback.format_exc() + "\n")
        except OSError:
            pass  # the message below still says what happened
        QMessageBox.critical(None, NAME, t("error.start", said=str(error), file=str(paths.ERROR_LOG)))
        return 1
    return app.exec()
