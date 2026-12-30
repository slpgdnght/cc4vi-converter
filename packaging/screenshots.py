"""Takes the pictures of the README with the real window, garments drawn by code and made-up folders."""
import os
import pathlib
import shutil
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]


def main(folder):
    os.environ["CC4VI_DATA"] = folder
    os.environ["QT_SCALE_FACTOR"] = "1.2"  # 1600x900 comes out as 1920x1080
    from PySide6.QtGui import QSurfaceFormat
    from PySide6.QtWidgets import QApplication
    from cc4vi import paths, runners, settings
    from cc4vi.converter import catalog
    from cc4vi.interface import theme
    from cc4vi.interface.window import Window
    from made_up import collection

    settings.change(game_folder="C:/Games/GTA VI", runner="vodka_continued", runner_folders={"vodka_continued": "C:/Games/VODKA-Continued"})
    catalog.import_all(collection(pathlib.Path(folder)), paths.LIBRARY, lambda *_: None)
    runners.detect = lambda: []
    runners.Runner.programs = property(lambda self: [pathlib.Path("vodka-continued.exe")])
    form = QSurfaceFormat()
    form.setDepthBufferSize(24)
    form.setSamples(4)
    QSurfaceFormat.setDefaultFormat(form)
    app = QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(theme.STYLE)
    with catalog.connect(paths.LIBRARY) as base:
        rows = {r["name"]: r["id"] for r in catalog.garments_of(base)}
    for name, inside in (("Summer", rows), ("Party", [n for n in rows if "Dot" in n])):
        catalog.set_collection(paths.LIBRARY, name)
        catalog.collect(paths.LIBRARY, name, [rows[n] for n in inside])
    paths.DATA = pathlib.Path("C:/Users/You/AppData/Local/CC4VI Converter/data")  # only for the label
    window = Window()
    window.show()
    window.setFixedSize(1600, 900)  # Windows would shorten it to fit the screen

    def wait(seconds=1.5):
        end = time.time() + seconds
        while window.busy or time.time() < end:
            app.processEvents()
            time.sleep(.01)

    def take(name):
        window.grab().save(str(ROOT / f"docs/images/{name}.png"))

    wait()
    page = window.pages["library"]
    for i in range(page.list.count()):
        if "Dress" in page.list.item(i).text():
            page.list.setCurrentRow(i)
    wait()
    take("library")
    for name in ("collections", "settings"):
        window.go(name)
        if name == "collections":
            names = window.pages[name].names
            names.setCurrentRow(names.count() - 1)
        wait()
        take(name)
    shutil.rmtree(folder, ignore_errors=True)
    os._exit(0)  # without closing: that would save settings in the made-up folder


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as made_up_folder:
        main(made_up_folder)
