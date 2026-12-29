"""VISE (VI Script Extender) in the chosen runner: it is what loads our clothes in the game.

Installing is left to the manager that comes inside VISE's own bundle (tools/vise-manage.py), which knows every runner
and keeps the user's settings and mods. Around it, this module checks the download, backs up every file that is about
to change, verifies the result and can put everything back.
"""
import json
import pathlib
import re
import shutil
import tempfile
import zipfile

from cc4vi import paths, runners
from cc4vi.components import base
from cc4vi.converter.mod_install import fresh_folder, save_copy
from cc4vi.localization import Problem, t

REPOSITORY = "letilav0/VISE"
ASSET = r"VISE-Runner-Bundle-(\d+(?:\.\d+){1,3})-windows-x64\.zip"
TESTED = "1.2.1"  # the version our clothes were seen working with; older ones lack functions we use or were not tried
PROXY = "xinput1_4.dll"
CORE = (PROXY, "vise_core.dll")
PLUGINS = ("vise-luau.asi", "vise-vfs.asi", "vise-textures.asi")  # those our mod needs
MANIFESTS = (".vise-manage-manifest.json", ".vise-install-manifest.json")
KEPT = ("vise.ini", "vise-bundle.json", "vise_item_preload.txt", *MANIFESTS)
BACKUPS = paths.RECORDS / "vise"


def bundle(home):
    try:
        found = json.loads((home / "vise-bundle.json").read_text("utf-8-sig"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def recorded(home):
    """{file: hashes} that VISE's installers wrote down. There may be two lists, from different installers."""
    out = {}
    for name in MANIFESTS:
        try:
            data = json.loads((home / name).read_text("utf-8-sig"))
        except (OSError, ValueError):
            continue
        rows = data.get("files") if isinstance(data, dict) else None
        pairs = [(r.get("path"), r.get("sha256")) for r in rows or [] if isinstance(r, dict)]
        hashes = data.get("file_hashes") if isinstance(data, dict) else None
        pairs += list(hashes.items()) if isinstance(hashes, dict) else [
            (r.get("path"), r.get("sha256")) for r in hashes or [] if isinstance(r, dict)]
        for path, digest in pairs:
            if isinstance(path, str) and isinstance(digest, str):
                out.setdefault(path.replace("\\", "/").lower(), set()).add(digest.lower())
    return out


def switched_off(home, name):
    """Where a program file waits if someone turned it off, or None."""
    for file in (home / f"{name}.off", (home / name).parent / ".disabled" / pathlib.Path(name).name):
        if file.is_file():
            return file
    return None


def needed_files():
    return (*CORE, *(f"plugins/{p}" for p in PLUGINS))


def log_says(home, version):
    """Whether the last session with this version loaded everything we need, according to vise.log."""
    log = home / "vise.log"
    if not log.is_file() or log.stat().st_mtime < (home / "vise_core.dll").stat().st_mtime:
        return False
    text = log.read_text("utf-8", errors="replace")
    return (f"bootstrap started; version={version};" in text and "matched target image:" in text
            and all(f"loaded plugin '{p}'" in text for p in PLUGINS))


class Vise(base.Component):
    id, name = "vise", "VISE"

    def status(self):
        runner = runners.current()
        if not runner:
            return base.Status("blocked", facts=(["error.no_runner", {}],))
        return self.status_in(runner)

    def status_in(self, runner):
        home, newest = runner.home, base.known_release(self.id)
        latest = newest.version if newest else ""
        facts = [["vise.in", {"runner": runner.adapter.name, "folder": str(home)}]]
        restore = ("restore",) if self.backups(runner) else ()
        info = bundle(home)
        version = str(info.get("version") or "")
        if not runner.programs:
            return base.Status("blocked", facts=(
                ["error.no_runner_at", {"runner": runner.adapter.name, "folder": str(runner.folder)}],))
        if not version and not (home / "vise_core.dll").is_file():
            return base.Status("missing", "", latest, tuple(facts), ("install", *restore))
        off = [f for f in needed_files() if not (home / f).is_file() and switched_off(home, f)]
        gone = [f for f in needed_files() if not (home / f).is_file() and f not in off]
        known = recorded(home) or self.recorded_here(runner)
        changed = [f for f in needed_files() if (home / f).is_file() and known.get(f.lower())
                   and base.sha256(home / f) not in known[f.lower()]]
        if gone:
            facts.append(["vise.gone", {"files": ", ".join(gone)}])
        if changed:
            facts.append(["vise.changed", {"files": ", ".join(changed)}])
        if off:
            facts.append(["vise.off", {"files": ", ".join(off)}])
        if gone or changed or not version:
            return base.Status("damaged", version, latest, tuple(facts), ("repair", *restore))
        if "packages" not in (info.get("features") or []) or base.older(version, TESTED):
            facts.append(["vise.too_old", {"needed": TESTED}])
            return base.Status("outdated", version, latest, tuple(facts), ("update", *restore))
        if off:
            return base.Status("disabled", version, latest, tuple(facts), ("enable", *restore))
        if base.older(TESTED, version):
            facts.append(["vise.newer", {"tested": TESTED}])
        worked = log_says(home, version)
        facts.append(["vise.seen", {}] if worked else ["vise.not_seen", {}])
        if base.older(version, latest):
            return base.Status("outdated", version, latest, tuple(facts), ("update", "repair", *restore))
        return base.Status("working" if worked else "ready", version, latest, tuple(facts), ("repair", *restore))

    def look(self):
        base.remember(self.id, base.release(REPOSITORY, ASSET))

    def do(self, action, report):
        runner = runners.needed()
        if runner.running():
            raise Problem("error.runner_open", runner=runner.adapter.name)
        if action == "enable":
            return self.enable(runner)
        if action == "restore":
            return self.restore(runner)
        report(t("progress.looking", name=self.name), 0, 0)
        version = str(bundle(runner.home).get("version") or "")
        found = base.known_release(self.id)
        if action != "repair" or not found or found.version != version:
            self.look()
            found = base.known_release(self.id)
        if base.older(found.version, version):
            raise Problem("error.vise_older", installed=version, latest=found.version)
        return self.install(runner, base.download(found, report), found.version, report)

    # ---- installing ----

    def install(self, runner, package, version, report):
        """Runs VISE's own installer on the runner, with a backup before and a check after."""
        save_copy(runner)
        with tempfile.TemporaryDirectory() as folder:
            manager = pathlib.Path(folder) / "vise-manage.py"
            manager.write_bytes(member(package, "tools/vise-manage.py"))
            order = (manager, "install", "--target", runner.home, "--bundle", package, "--platform", "windows",
                     "--keep-kerosene-hotkeys", "--json")
            report(t("progress.vise_plan"), 0, 0)
            plan = answer(base.python(*order, "--dry-run"))
            home = pathlib.Path(plan["target"])
            backup = self.back_up(runner, home, plan["actions"])
            report(t("progress.vise_install", version=version), 0, 0)
            try:
                answer(base.python(*order))
                verify(home, package, version)
            except (Problem, OSError, base.subprocess.TimeoutExpired) as error:
                note_result(backup, home)
                put_back(backup)
                raise Problem("error.vise_undone", why=error.data if isinstance(error, Problem)
                              else ["error.other", {"said": str(error)}]) from None
        note_result(backup, home)
        (home / "packages").mkdir(exist_ok=True)
        return ["vise.done", {"version": version, "backup": str(backup)}]

    def back_up(self, runner, home, actions):
        """Copies every file the installer says it will touch. What does not exist yet is written down as new."""
        folder = fresh_folder(BACKUPS, runner.adapter.id)
        folder.mkdir(parents=True)
        names = {a["path"].replace("\\", "/") for a in actions if a["action"] not in ("unchanged", "keep", "warn", "skip")}
        names |= set(KEPT) | set(needed_files())
        old, new = [], []
        for name in sorted(names):
            file = inside(home, name)
            if file is None or file.is_dir():
                continue
            if file.is_file():
                (folder / "files" / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file, folder / "files" / name)
                if base.sha256(file) != base.sha256(folder / "files" / name):
                    raise Problem("error.backup")
                old.append(name)
            else:
                new.append(name)
        (folder / "backup.json").write_text(json.dumps({
            "home": str(home), "runner": runner.adapter.id, "version": str(bundle(home).get("version") or ""),
            "old": old, "new": new, "after": {}, "used": False}, indent=1), encoding="utf-8")
        return folder

    def backups(self, runner):
        """Backups of this runner that can still be put back, newest first."""
        out = []
        for file in sorted(BACKUPS.glob("*/backup.json"), reverse=True):
            facts = json.loads(file.read_text("utf-8"))
            if not facts["used"] and pathlib.Path(facts["home"]) == runner.home and facts["after"]:
                out.append(file.parent)
        return out

    def recorded_here(self, runner):
        """What this program installed, as long as nobody has installed another version since."""
        for backup in self.backups(runner)[:1]:
            after = json.loads((backup / "backup.json").read_text("utf-8"))["after"]
            if after.get("vise-bundle.json") == base.sha256(runner.home / "vise-bundle.json"):
                return {name.lower(): {digest} for name, digest in after.items()}
        return {}

    def restore(self, runner):
        found = self.backups(runner)
        if not found:
            raise Problem("error.no_backup")
        left = put_back(found[0])
        return ["vise.restored_left", {"files": ", ".join(left)}] if left else ["vise.restored", {}]

    def enable(self, runner):
        """Turns on again what someone switched off: the file only changes its name back."""
        done = []
        for name in needed_files():
            file, off = runner.home / name, switched_off(runner.home, name)
            if not file.exists() and off:
                off.rename(file)
                done.append(name)
        return ["vise.enabled", {"files": ", ".join(done)}]


def inside(home, name):
    """The file `name` of the runner, or None if the name points outside it."""
    if not name or re.match(r"[/\\]|[A-Za-z]:", name) or ".." in pathlib.PurePosixPath(name).parts:
        return None
    return home / name


def member(package, name):
    """A file of the bundle, whatever its top folder is called."""
    try:
        with zipfile.ZipFile(package) as archive:
            found = [i for i in archive.infolist() if i.filename == name or i.filename.split("/", 1)[-1] == name]
            if len(found) == 1:
                return archive.read(found[0])
    except (zipfile.BadZipFile, OSError):
        pass
    raise Problem("error.unexpected", what=f"VISE bundle, {name}")


def answer(done):
    """The JSON the manager prints, or a Problem with what it said."""
    try:
        found = json.loads(done.stdout)
        if done.returncode == 0 and isinstance(found.get("actions"), list) and found.get("target"):
            return found
    except (ValueError, AttributeError):
        pass
    said = (done.stderr.strip() or done.stdout.strip() or str(done.returncode)).splitlines()
    raise Problem("error.vise_installer", said=" ".join(said[-3:])[-400:])


def verify(home, package, version):
    """The files we need must be those of the bundle, bit by bit."""
    if str(bundle(home).get("version")) != version:
        raise Problem("error.vise_check", file="vise-bundle.json")
    sums = {name.strip(" *"): digest.lower() for digest, _, name in
            (line.partition(" ") for line in member(package, "SHA256SUMS.txt").decode("utf-8-sig").splitlines())}
    for name in needed_files():
        if not (home / name).is_file() or base.sha256(home / name) != sums.get(name):
            raise Problem("error.vise_check", file=name)


def note_result(backup, home):
    """Writes down how each file ended up, so that restoring never deletes something changed later."""
    file = backup / "backup.json"
    facts = json.loads(file.read_text("utf-8"))
    facts["after"] = {n: base.sha256(home / n) for n in (*facts["old"], *facts["new"]) if (home / n).is_file()}
    file.write_text(json.dumps(facts, indent=1), encoding="utf-8")


def put_back(backup):
    """Leaves the runner as before the installation. Returns the files left alone because they changed since."""
    file = backup / "backup.json"
    facts = json.loads(file.read_text("utf-8"))
    home, left = pathlib.Path(facts["home"]), []
    for name in facts["new"]:
        target = home / name
        if target.is_file():
            if base.sha256(target) == facts["after"].get(name):
                target.unlink()
            else:
                left.append(name)
    for name in facts["old"]:
        target, now = home / name, facts["after"].get(name)
        if target.is_file() and now and base.sha256(target) != now:
            if name not in KEPT or name in ("vise.ini", "vise_item_preload.txt"):
                left.append(name)  # the user changed it afterwards
                continue
        base.write(target, (backup / "files" / name).read_bytes())
    facts["used"] = True
    file.write_text(json.dumps(facts, indent=1), encoding="utf-8")
    return left


COMPONENT = Vise()


def check_ready(runner):
    """Refuses to put clothes where VISE could not load them."""
    now = COMPONENT.status_in(runner)
    if now.state in ("missing", "damaged", "disabled", "blocked") or (
            now.state == "outdated" and base.older(now.version, TESTED)):
        raise Problem("error.vise_not_ready", state=f"@component_state.{now.state}", runner=runner.adapter.name)
