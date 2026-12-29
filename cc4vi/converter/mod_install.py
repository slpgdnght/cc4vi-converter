"""Puts our mod in a runner and takes it out. Only the folder `packages/sims_cc` is touched.

Before each change the saves are copied, and it refuses if that folder holds anything the program did not put there.
"""
import datetime
import hashlib
import pathlib
import re
import shutil

from cc4vi import paths
from cc4vi.localization import Problem

RECORDS = paths.RECORDS
NAME = "sims_cc"


def tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def listing_of(home, records):
    """The list of what was put in that runner. One per folder: several runners can carry the mod."""
    place = hashlib.sha256(str(pathlib.Path(home).resolve()).lower().encode()).hexdigest()[:8]
    return records / f"sims-cc-{place}.txt"


def installed(runner, records=None):
    """(mod folder, its list of files, what is recorded as put there)."""
    target, listing = runner.packages / NAME, listing_of(runner.home, records or RECORDS)
    lines = listing.read_text("utf-8").splitlines() if listing.is_file() else []
    return target, listing, {b: a for a, b in (line.split("  ", 1) for line in lines if line and not line.startswith("#"))}


def check(runner, records=None):
    """The installed mod has to be exactly the one the program put there."""
    if not runner.programs:
        raise Problem("error.no_runner_at", runner=runner.adapter.name, folder=str(runner.folder))
    if runner.running():
        raise Problem("error.runner_open", runner=runner.adapter.name)
    target, listing, known = installed(runner, records)
    if target.exists() and tree(target) != known:
        raise Problem("error.strange_files", folder=str(target))
    return target, listing


def fresh_folder(parent, name):
    """`name` with the date, never one that exists."""
    first = parent / f"{name}-{datetime.datetime.now():%Y%m%d-%H%M%S}"
    folder, number = first, 1
    while folder.exists():
        number += 1
        folder = first.with_name(f"{first.name}-{number}")
    return folder


def save_copy(runner, records=None):
    """Copies the saved games. Returns the folder with the copy, or None if the runner has none."""
    found = runner.saves()
    if not found:
        return None
    copies = fresh_folder((records or RECORDS) / "saves", f"before-update-{runner.adapter.id}")
    for number, folder in enumerate(found, 1):
        copy = copies / f"{number}-{folder.parent.name}"
        shutil.copytree(folder, copy)
        with open(copies / "where.txt", "a", encoding="utf-8") as note:
            note.write(f"{copy.name}  {folder}\n")
        if tree(folder) != tree(copy):
            raise Problem("error.save_copy")
    return copies


def install(source, runner, records=None):
    """Puts the mod of the folder `source`. Returns the folder with the copy of the saves."""
    target, listing = check(runner, records)
    copies = save_copy(runner, records)
    runner.packages.mkdir(exist_ok=True)
    fresh, old = (runner.packages.parent / f"{NAME}.{end}" for end in ("new", "old"))
    shutil.rmtree(fresh, ignore_errors=True)
    shutil.copytree(source, fresh)
    facts = tree(source)
    if tree(fresh) != facts:
        shutil.rmtree(fresh)
        raise Problem("error.mod_copy")
    if target.exists():
        shutil.rmtree(old, ignore_errors=True)
        target.rename(old)
    try:
        fresh.rename(target)
    except OSError:
        if old.exists():
            old.rename(target)
        raise
    write_listing(listing, target, facts)
    shutil.rmtree(old, ignore_errors=True)
    return copies


def write_listing(listing, target, facts):
    listing.parent.mkdir(parents=True, exist_ok=True)
    listing.write_text(f"# Installed on {datetime.datetime.now():%Y-%m-%d %H:%M} in {target}\n"
                       "# To undo it, use the In game page of CC4VI Converter.\n"
                       + "".join(f"{v}  {k}\n" for k, v in facts.items()), encoding="utf-8")


def uninstall(runner, records=None):
    """Takes the mod out. Returns (whether it was there, folder with the copy of the saves)."""
    target, listing = check(runner, records)
    if not target.exists():
        return False, None
    copies = save_copy(runner, records)
    shutil.rmtree(target)
    listing.write_text(f"# Removed on {datetime.datetime.now():%Y-%m-%d %H:%M} from {target}\n", encoding="utf-8")
    return True, copies


def status(runner, records=None):
    """What is known of the mod in that runner: garments, date, whether it is intact and whether VISE has loaded it.

    `seen` is only True if VISE's log is newer than the mod and says it added its models.
    """
    target, listing, known = installed(runner, records)
    if not target.is_dir():
        return {"installed": False, "garments": 0, "intact": True, "seen": False, "date": ""}
    try:
        script = (target / "scripts/main.luau").read_text("utf-8")
    except OSError:
        script = ""
    head = listing.read_text("utf-8").split("\n", 1)[0] if listing.is_file() else ""
    date = re.search(r"\d{4}-\d\d-\d\d \d\d:\d\d", head)
    log, seen = runner.home / "vise.log", False
    if listing.is_file() and log.is_file() and log.stat().st_mtime > listing.stat().st_mtime:
        text = log.read_text("utf-8", errors="replace")
        seen = any("registered_addon" in line and f"packages\\{NAME}\\" in line.replace("/", "\\")
                   for line in text.splitlines())
    return {"installed": True, "garments": len(re.findall(r"\{ (?:item|articulo) = 0x", script)),
            "intact": tree(target) == known, "seen": seen, "date": date[0] if date else ""}
