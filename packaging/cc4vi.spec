# PyInstaller recipe. Use packaging/build.py, which also prepares the version, licences, portable version and installer.
import importlib.util
import pathlib
import sys

from PyInstaller.utils.hooks import collect_submodules, copy_metadata
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo)

ROOT = pathlib.Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from cc4vi import NAME, VERSION  # noqa: E402

# The scripts of VISE are downloaded later and run by this same program, so the whole standard library goes in:
# what they import cannot be known when building.
LEFT_OUT = {"antigravity", "curses", "ensurepip", "idlelib", "lib2to3", "test", "this", "tkinter", "turtle", "turtledemo", "venv",
            "pydoc_data", "_tkinter"}
library = [m for m in sys.stdlib_module_names if m not in LEFT_OUT and importlib.util.find_spec(m)]
for package in [m for m in library if importlib.util.find_spec(m).submodule_search_locations]:
    library += collect_submodules(package, filter=lambda name: ".test" not in name and "tzdata" not in name)

numbers = (*map(int, VERSION.split(".")), 0)
version = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[StringFileInfo([StringTable("040904B0", [
        StringStruct("CompanyName", f"{NAME} contributors"), StringStruct("FileDescription", NAME),
        StringStruct("FileVersion", VERSION), StringStruct("InternalName", NAME),
        StringStruct("LegalCopyright", "GPL-3.0-or-later"), StringStruct("OriginalFilename", f"{NAME}.exe"),
        StringStruct("ProductName", NAME), StringStruct("ProductVersion", VERSION)])]),
        VarFileInfo([VarStruct("Translation", [0x409, 1200])])])

a = Analysis(
    [str(ROOT / "cc4vi/__main__.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "cc4vi/resources"), "cc4vi/resources"), (str(ROOT / "requirements.txt"), "."),
           *copy_metadata("numpy"), *copy_metadata("pillow"), *copy_metadata("PySide6-Essentials")],
    hiddenimports=[*library, *collect_submodules("cc4vi")],
    excludes=sorted(LEFT_OUT))
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name=NAME, console=False, upx=False, version=version,
          icon=str(ROOT / "cc4vi/resources/brand/icon.ico"))
COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)
