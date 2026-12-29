"""Builds everything that is published, from a clean copy of the source code:

  python -m pip install -r requirements-build.txt
  python packaging/build.py

Leaves in `build/release` the installer, the portable version and their hashes. `--no-installer` skips Inno Setup.
"""
import argparse
import hashlib
import importlib.metadata
import json
import os
import pathlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cc4vi import NAME, VERSION  # noqa: E402

BUILD, HERE = ROOT / "build", ROOT / "packaging"
APP, RELEASE = BUILD / "dist" / NAME, BUILD / "release"
INNO = ("https://github.com/jrsoftware/issrc/releases/download/is-6_7_4/innosetup-6.7.4.exe",
        "a549929319f9120716677c685535ca4671e4b937b5fdc87e2585f32d8eb30e8c")
PORTABLE = f"""{NAME}, portable version.

While this file is here, your library is kept in the "data" folder next to the program.
To update: replace everything except "data".
"""


def run(*order, **more):
    print(">", *(pathlib.Path(o).name if os.sep in str(o) else o for o in order[:6]), flush=True)
    subprocess.run([str(o) for o in order], check=True, **more)


def build_app():
    shutil.rmtree(BUILD / "dist", ignore_errors=True)
    run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN", "--distpath", BUILD / "dist",
        "--workpath", BUILD / "work", HERE / "cc4vi.spec", cwd=ROOT,
        env=os.environ | {"PYTHONHASHSEED": "1", "SOURCE_DATE_EPOCH": os.environ.get("SOURCE_DATE_EPOCH", "1798502400")})


def add_licences():
    """The licence of the program and of everything it carries inside."""
    shutil.copy2(ROOT / "LICENSE", APP / "LICENSE.txt")
    folder = APP / "licenses"
    folder.mkdir()
    shutil.copy2(ROOT / "THIRD-PARTY-NOTICES.md", folder)
    shutil.copy2(HERE / "licenses/LGPL-3.0.txt", folder / "Qt and PySide6 - LGPL-3.0.txt")
    shutil.copy2(pathlib.Path(sys.base_prefix) / "LICENSE.txt", folder / "Python.txt")
    for name in ("numpy", "pillow", "pyinstaller"):
        found = importlib.metadata.distribution(name)
        for file in found.files:
            if ".dist-info" in file.parts[0] and "licen" in str(file).lower():
                parts = file.parts[1:]
                target = folder / name / "/".join(p for p in parts if p != "licenses")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file.locate(), target)


def check():
    """The program checks itself, without the environment it was built with."""
    report = BUILD / "self-check.json"
    report.unlink(missing_ok=True)
    clean = {k: v for k, v in os.environ.items() if k.upper() not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")}
    clean["PATH"] = str(pathlib.Path(os.environ["SystemRoot"]) / "System32")
    done = subprocess.run([str(APP / f"{NAME}.exe"), "--self-check", str(report)], env=clean, cwd=BUILD, timeout=300)
    print(report.read_text("utf-8") if report.is_file() else "no report")
    if done.returncode or not json.loads(report.read_text("utf-8"))["frozen"]:
        sys.exit("The program did not pass its own check.")


def pack_portable():
    target = RELEASE / f"{NAME} Portable.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for file in sorted(APP.rglob("*")):
            if file.is_file():
                archive.write(file, f"{NAME}/{file.relative_to(APP).as_posix()}")
        archive.writestr(f"{NAME}/portable.txt", PORTABLE)


def inno():
    """The Inno Setup compiler, in `build/inno`: nothing is installed in Windows."""
    compiler = BUILD / "inno/ISCC.exe"
    if not compiler.is_file():
        url, digest = INNO
        setup = BUILD / url.rsplit("/", 1)[-1]
        if not setup.is_file():
            urllib.request.urlretrieve(url, setup)
        if hashlib.sha256(setup.read_bytes()).hexdigest() != digest:
            sys.exit(f"{setup.name} is not the official file.")
        run(setup, "/PORTABLE=1", "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", f"/DIR={BUILD / 'inno'}")
    return compiler


def build_installer():
    art = BUILD / "art"
    art.mkdir(exist_ok=True)
    logo = Image.open(ROOT / "cc4vi/resources/brand/logo.png").convert("RGBA")
    for name, size, back in (("large", (328, 628), "#3d150b"), ("small", (110, 110), "#ffffff")):
        picture = Image.new("RGB", size, back)
        width = size[0] * 9 // 10
        own = logo.resize((width, width * logo.height // logo.width), Image.LANCZOS)
        picture.paste(own, ((size[0] - own.width) // 2, (size[1] - own.height) // 2), own)
        picture.save(art / f"{name}.bmp")
    run(inno(), "/Qp", f"/DVersion={VERSION}", f"/DSource={APP}", f"/DOutput={RELEASE}", f"/DArt={art}", HERE / "installer.iss")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-installer", action="store_true")
    args = parser.parse_args()
    BUILD.mkdir(exist_ok=True)
    build_app()
    add_licences()
    check()
    shutil.rmtree(RELEASE, ignore_errors=True)
    RELEASE.mkdir()
    pack_portable()
    if not args.no_installer:
        build_installer()
    files = sorted(p for p in RELEASE.iterdir())
    sums = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files)
    (RELEASE / "SHA256SUMS.txt").write_text(sums, encoding="utf-8", newline="\n")
    print(f"{NAME} {VERSION}:", *(f"\n  {p.name}  {p.stat().st_size / 1e6:.0f} MB" for p in files))


if __name__ == "__main__":
    main()
