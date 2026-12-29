"""Installs what was built in `build/trial`, updates it, and uninstalls it, checking that the library survives.

It creates and removes the entries of a normal installation, so it refuses to run if the program is already installed.
"""
import pathlib
import shutil
import subprocess
import sys
import time
import winreg

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cc4vi import NAME, VERSION  # noqa: E402

TRIAL = ROOT / "build/trial folder"
SETUP = ROOT / "build/release" / f"{NAME} Setup.exe"
KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{7B0E2B0C-5C0F-4B7E-9C57-CC4F1C0A6E21}_is1"
SILENT = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")


def registered():
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, KEY) as key:
                return {name: winreg.QueryValueEx(key, name)[0] for name in ("DisplayName", "DisplayVersion", "InstallLocation")}
        except OSError:
            pass
    return None


def must(good, what):
    print("ok  " if good else "FAIL", what, flush=True)
    if not good:
        sys.exit(1)


def install():
    log = ROOT / "build/setup.log"
    subprocess.run([SETUP, *SILENT, "/CURRENTUSER", f"/DIR={TRIAL}", "/MERGETASKS=!desktopicon", f"/LOG={log}"], check=True, timeout=300)


def main():
    if registered():
        sys.exit("The program is already installed on this computer: nothing has been done.")
    shutil.rmtree(TRIAL, ignore_errors=True)
    library = ROOT / "build/trial library"
    shutil.rmtree(library, ignore_errors=True)
    program = TRIAL / f"{NAME}.exe"
    install()
    must(program.is_file(), "installs")
    must((registered() or {}).get("DisplayVersion") == VERSION, "appears among the programs of Windows")
    # A library in use, and a file of an older version that must go when updating.
    window = subprocess.Popen([program, "--data", library])
    time.sleep(12)
    must(window.poll() is None and library.is_dir(), "opens")
    blocked = subprocess.run([SETUP, *SILENT, "/CURRENTUSER", f"/DIR={TRIAL}"], timeout=120).returncode
    must(blocked != 0 and window.poll() is None, "does not update while the program is open")
    window.kill()
    window.wait()
    (library / "settings.json").write_text('{"language": "es"}', encoding="utf-8")
    (TRIAL / "_internal/old-version.txt").write_text("old")
    (TRIAL / "mine.txt").write_text("a file of the user")
    time.sleep(1)
    install()
    must(program.is_file() and not (TRIAL / "_internal/old-version.txt").exists(), "updates, without leftovers of the old version")
    report = ROOT / "build/installed-check.json"
    must(subprocess.run([program, "--self-check", report], timeout=300).returncode == 0, "the installed program checks itself")
    subprocess.run([TRIAL / "unins000.exe", *SILENT], check=True, timeout=120)
    for _ in range(40):  # the uninstaller goes on by itself for a moment
        if not program.exists() and not registered():
            break
        time.sleep(.5)
    must(not program.exists() and not registered(), "uninstalls")
    must((TRIAL / "mine.txt").is_file(), "leaves files that are not its own")
    must((library / "settings.json").read_text("utf-8") == '{"language": "es"}', "the library is still there")
    shutil.rmtree(TRIAL)
    shutil.rmtree(library)


if __name__ == "__main__":
    main()
