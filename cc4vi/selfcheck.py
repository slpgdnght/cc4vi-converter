"""Checks that a build is complete, with an empty library: `CC4VI Converter.exe --self-check report.json`.

It opens the real window without showing it, visits every page in every language, starts a worker process and runs a
script. It needs neither the game nor the external tools, so it also runs on GitHub.
"""
import importlib
import json
import os
import pathlib
import pkgutil
import sys
import tempfile
import traceback
from concurrent.futures import ProcessPoolExecutor

# What the scripts that are downloaded later import: nothing in our own code names all of it.
SCRIPTS_USE = ("argparse", "collections", "dataclasses", "difflib", "fnmatch", "hashlib", "io", "json", "math", "os", "pathlib",
               "re", "shutil", "signal", "stat", "string", "struct", "subprocess", "sys", "tarfile", "tempfile", "threading",
               "time", "typing", "zipfile", "zlib", "numpy", "PIL.Image")


def worker(number):
    from cc4vi.converter import wardrobe  # loaded in the worker, as when building the mod
    return number * 2, len(wardrobe.PLACES), os.getpid()


def modules():
    import cc4vi
    names = [m.name for m in pkgutil.walk_packages(cc4vi.__path__, "cc4vi.") if not m.name.endswith("__main__")]
    for name in (*names, *SCRIPTS_USE):
        importlib.import_module(name)
    return len(names)


def workers():
    with ProcessPoolExecutor(2) as pool:
        doubles, places, pids = zip(*pool.map(worker, range(4)))
    assert doubles == (0, 2, 4, 6) and places[0] and os.getpid() not in pids
    return f"{len(set(pids))} processes"


def script():
    from cc4vi.components import base
    with tempfile.TemporaryDirectory() as folder:
        file = pathlib.Path(folder) / "check.py"
        file.write_text("import sys, json, zipfile\nprint(json.dumps([__name__, sys.argv[1:], '€']))\nsys.exit(3)", encoding="utf-8")
        done = base.python(file, "a b", "--json")
    assert done.returncode == 3 and json.loads(done.stdout) == ["__main__", ["a b", "--json"], "€"], (done.stdout, done.stderr)
    return "output and exit code arrive"


def window():
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QMessageBox
    from cc4vi import localization
    from cc4vi.interface import theme
    from cc4vi.interface.window import PAGES, Window
    app, warnings = QApplication.instance() or QApplication([]), []
    QMessageBox.warning = staticmethod(lambda *a: warnings.append(a[1:]))
    app.setStyle("Fusion")
    app.setStyleSheet(theme.STYLE)
    assert QIcon(str(theme.BRAND / "icon.ico")).availableSizes() and not theme.logo(100).isNull()
    for language in localization.languages():
        localization.use(language)
        own = Window()
        own.show()
        for name, _ in PAGES:
            own.go(name)
            while own.busy:
                app.processEvents()
        own.close()
    assert not warnings, warnings
    return f"{len(PAGES)} pages in {len(localization.languages())} languages"


def packages():
    from cc4vi.components import python_packages
    status = python_packages.COMPONENT.status()
    assert status.state == "ready", status.facts
    return status.facts[0][1]["packages"]


def main(report):
    found = {"frozen": bool(getattr(sys, "frozen", False)), "python": sys.version.split()[0]}
    good = True
    for check in (modules, packages, script, workers, window):
        try:
            found[check.__name__] = {"ok": True, "found": check()}
        except Exception:
            good = False
            found[check.__name__] = {"ok": False, "error": traceback.format_exc()}
    pathlib.Path(report).write_text(json.dumps(found, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0 if good else 1
