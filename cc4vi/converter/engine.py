"""Joins the steps: fits a garment of the library, takes it to the mod and puts the mod in the chosen runner.

The window uses it, but it does not depend on the window.
"""
import json
import pathlib
import shutil
import threading

from PIL import Image

from cc4vi import paths, runners, settings
from cc4vi.converter import (
    atlas, bodies, casp, catalog, convert, dbpf, fitting, glb, mod_install, naming, retouching, textures, wardrobe)
from cc4vi.localization import Problem, t

MOD = paths.OUTPUT / "mods/sims_cc"
WORK = paths.OUTPUT / "work"
KINDS = {5: "full", 6: "top", 7: "bottom", 8: "shoes"}  # body part in The Sims -> Modmee's kind
_heavy = threading.Lock()  # Modmee and the mod use fixed folders: one at a time


def quiet(text, done=0, total=0):
    """What `report` looks like: a text and, if known, how far it is."""


def place_of(row):
    """Wardrobe section of a garment, or a Problem that explains why it has none."""
    kind, name = row["category"], row["name"].lower()
    if kind == naming.TOPS:
        return "tops"
    if kind == naming.COATS:
        return "jackets"
    if kind == naming.PANTS:
        return "shorts" if "short" in name else "pants"
    if kind == naming.DRESSES:
        return "dresses"
    if kind == naming.SKIRTS:
        return "skirts"
    if kind == naming.SHOES:
        return "boots" if "boot" in name or "bota" in name else "shoes"
    raise Problem("error.no_place", kind=f"@category.{kind}")


def check_place(row, who):
    place = place_of(row)
    if place not in wardrobe.PLACES[who]:
        raise Problem("error.no_section", who=who.title(), place=f"@place.{place}")
    return place


def garment(library, ident):
    with catalog.connect(library) as base:
        row, = (r for r in catalog.garments_of(base) if r["id"] == ident)
    if not row["records"]:
        raise Problem("error.import_again")
    return row


def folder_of(library, ident, who):
    return library / "fits" / ident / who


def is_fitted(library, ident, who):
    return (folder_of(library, ident, who) / "fit.json").is_file()


def adjust_of(row, who):
    return fitting.Adjust(**json.loads(row["adjustments"] or "{}").get(who, {}))


def fit(library, ident, who, adjust=None):
    """Fits the garment to the body and saves the result. If nothing has changed, it is reused.

    Returns (fitted garment, image, Modmee's notes).
    """
    row = garment(library, ident)
    adjust = adjust or adjust_of(row, who)
    job, shown = folder_of(library, ident, who), json.loads(row["shown"])
    if not shown:
        raise Problem("error.unreadable_garment")
    kind = KINDS.get(row["body"])
    if not kind:
        raise Problem("error.no_fit_for_kind")
    stamp = json.dumps([row["records"], kind, shown[0], adjust, fitting.TOOL_SHA256])
    record = job / "fit.json"
    if record.is_file():
        saved = json.loads(record.read_text("utf-8"))
        if saved["stamp"] == stamp:
            return fitting.read_fit((job / "fit.mgf").read_bytes()), Image.open(job / "print.png"), saved["notes"]
    with _heavy:
        shutil.rmtree(job, ignore_errors=True)
        job.mkdir(parents=True)
        model = original(library, row)
        fitted, image, notes = fitting.shape(model, job, who, kind, row["name"][:60], adjust)
        image.save(job / "print.png")
        if retouch_file(library, ident, who).is_file():
            shutil.copyfile(job / "fit.mgf", job / "base.mgf")
            fitted = write_retouch(library, ident, who, sheet(library, ident, who))
        record.write_text(json.dumps({"stamp": stamp, "notes": notes}, ensure_ascii=False), encoding="utf-8")
    with catalog.connect(library) as base, base:
        kept = json.loads(row["adjustments"] or "{}") | {who: adjust._asdict()}
        base.execute("UPDATE garments SET adjustments=?, state='ready', state_manual=NULL WHERE id=?",
                     (json.dumps(kept), ident))
    return fitted, image, notes


def retouch_file(library, ident, who):
    """The edits live outside the folder of the fit, which is made again each time."""
    return library / "fits" / ident / f"retouch_{who}.npz"


def sheet(library, ident, who):
    """The fitted garment, ready to be retouched by hand."""
    job, edits = folder_of(library, ident, who), retouch_file(library, ident, who)
    base = job / "base.mgf"
    data = (base if base.is_file() else job / "fit.mgf").read_bytes()
    return retouching.Sheet(data, edits if edits.is_file() else None)


def write_retouch(library, ident, who, work):
    job, edits = folder_of(library, ident, who), retouch_file(library, ident, who)
    base = job / "base.mgf"
    if not base.is_file():
        shutil.copyfile(job / "fit.mgf", base)
    if work.stamp != sheet(library, ident, who).stamp:  # it was fitted again while being retouched
        work.save(edits)
        work = sheet(library, ident, who)
    (job / "saved.txt").unlink(missing_ok=True)  # the model for the game is made again on export
    if work.changed():
        work.save(edits)
    else:
        edits.unlink(missing_ok=True)
    data = work.data()
    (job / "fit.mgf").write_bytes(data)
    return fitting.read_fit(data)


def retouch(library, ident, who, work):
    """Saves the edits. Returns the garment as it ends up."""
    with _heavy:
        return write_retouch(library, ident, who, work)


def original(library, row):
    """The GLB of the garment as it comes from The Sims, with its first readable variant."""
    folder, first = library / "fits" / row["id"], json.loads(row["shown"])[0]
    model = folder / "original.glb"
    record = pathlib.Path(row["file"])
    if not record.is_file():
        raise Problem("error.original_gone", file=str(record))
    if not model.is_file() or model.stat().st_mtime < record.stat().st_mtime:
        members = [int(f, 16) for f in json.loads(row["records"])]
        convert.convert(record, folder, None, first - 1, len(members), members, other_meshes(library, record), False)
        (folder / f"variant_{first:02d}.glb").replace(model)
        model.touch()
    return model


def variant_texture(row, number):
    """The texture of a variant, as it comes from The Sims."""
    with open(row["file"], "rb") as f:
        entries = {(e.type, e.group, e.instance): e for e in dbpf.read_index(f)}
        wanted = int(json.loads(row["records"])[number - 1], 16)
        part = next(casp.parse(dbpf.read_resource(f, e)) for k, e in entries.items()
                    if k[0] == dbpf.CASP and k[2] == wanted)
        if part.diffuse not in entries:
            raise Problem("error.variant", number=number, why=["error.no_texture", {}])
        return textures.decode(part.diffuse[0], dbpf.read_resource(f, entries[part.diffuse]))


def other_meshes(library, source):
    with catalog.connect(library) as base:
        files = [pathlib.Path(r["path"]) for r in base.execute("SELECT path FROM files")]
    return {key: path for path in files if path != source and path.is_file() for key in catalog.meshes_in(path)}


def variant_picture(library, ident, who, number):
    """The print of a variant, laid out like that of the fitted garment."""
    job = folder_of(library, ident, who)
    target = job / f"print_{number:02d}.png"
    if not target.is_file():
        row, layout = garment(library, ident), []
        glb.rework(original(library, row).read_bytes(), lambda *x: layout.extend(x) or (x[0], x[2]))
        image = variant_texture(row, number)
        uv, faces, first = layout
        # The original of the first one decides the layout, so that all of them share the model.
        atlas.square(atlas.repack(uv, faces, image, first)[1]).save(target, compress_level=1)
    return target


def chosen(library):
    """The variants chosen for the mod."""
    with catalog.connect(library) as base:
        return [dict(r) for r in base.execute("SELECT * FROM mod ORDER BY rowid")]


def playable(library):
    """The chosen ones that will reach the game: not the garments that are only in collections turned off."""
    groups = catalog.collections_of(library)
    off = set().union(*(g["garments"] for g in groups if not g["active"]))
    on = set().union(*(g["garments"] for g in groups if g["active"]))
    return [c for c in chosen(library) if c["garment"] not in off - on]


def choose(library, ident, who, numbers):
    """Leaves in the mod exactly those variants of the garment for that character."""
    row = garment(library, ident)
    if numbers:
        check_place(row, who)
    with catalog.connect(library) as base, base:
        old = {r["variant"] for r in base.execute("SELECT variant FROM mod WHERE garment=? AND who=?", (ident, who))}
        for number in old - set(numbers):
            base.execute("DELETE FROM mod WHERE garment=? AND who=? AND variant=?", (ident, who, number))
        for number in sorted(set(numbers) - old):
            # The key never changes: the number under which the game saves the garment comes from it.
            base.execute("INSERT INTO mod VALUES (?,?,?,?,?)", (ident, number, who, f"{ident}_{number:02d}_{who}", None))


def item_name(row, choice, alone):
    return choice["name"] or (row["name"] if alone else f"{row['name']} {choice['variant']:02d}")


def saved_entry(job):
    """The garment already saved for the game by Modmee, or None. The path is kept relative to the project's store."""
    note = job / "saved.txt"
    entry = fitting.PLUGINS / note.read_text("utf-8").strip() if note.is_file() else None
    return entry if entry and entry.is_dir() else None


# What is shown under a garment, kept in the library: "all" the body and, under a dress or a one-piece, no underwear.
BODY_CHOICES = ("auto", "all", "underwear", "hips", "full")


def body_choices(row, who):
    """Those that make a difference for this garment: it depends on the game records of its wardrobe section."""
    try:
        place = place_of(row)
    except Problem:
        return ()
    if "open" not in wardrobe.PLACES[who].get(place, {}):
        return ()
    only = {"hips": "pants", "underwear": "dresses"}
    return tuple(c for c in BODY_CHOICES if only.get(c, place) == place)


def body_setting(row, who):
    return json.loads(row["adjustments"] or "{}").get("body", {}).get(who, "auto")


def set_body_setting(library, ident, who, choice):
    row = garment(library, ident)
    kept = json.loads(row["adjustments"] or "{}")
    kept["body"] = kept.get("body", {}) | {who: choice}
    with catalog.connect(library) as base, base:
        base.execute("UPDATE garments SET adjustments=? WHERE id=?", (json.dumps(kept), ident))


def under(row, who, place, job):
    """What the game has to hide under the garment (`Garment.under`): what the user chose or, by its shape, what
    leaves no skin missing. A dress or one-piece that shows the body takes the underwear off too, if it covers the
    trunk as a top does.
    """
    choice = body_setting(row, who)
    if choice != "auto":
        given = {"full": "", "underwear": "all", "all": "bare" if place == "dresses" else "all"}
        return given.get(choice, choice)
    body = bodies.load(who)
    if place not in bodies.COVERAGE or body is None:
        return ""
    fitted = fitting.read_fit((job / "fit.mgf").read_bytes())

    def enough(low, high, share):
        return bodies.covered(body, fitted.position, fitted.faces, low, high) >= share

    if enough(*bodies.COVERAGE[place]):
        return ""
    # Trousers that stop short of the ankle but cover the hips and thighs still have to hide them.
    if place == "pants" and enough(*bodies.HIPS_AND_THIGHS):
        return "hips"
    return "bare" if place == "dresses" and enough(*bodies.COVERAGE["tops"]) else "all"


def build(library, report=quiet, shirts=None):
    """Creates the mod with everything chosen, in `output/mods/sims_cc`. Returns how many garments it holds.

    `shirts`: a VI Shirt Studio package whose tables have to be merged, because VISE loads only one.
    """
    choices = playable(library)
    if not choices:
        raise Problem("error.nothing_chosen")
    game = runners.game_folder()
    if not game or not runners.is_game(game):
        raise Problem("error.no_game")
    garments, groups = [], {}
    for choice in choices:
        groups.setdefault((choice["garment"], choice["who"]), []).append(choice)
    for done, ((ident, who), members) in enumerate(groups.items(), 1):
        row = garment(library, ident)
        report(t("progress.preparing", name=row["name"], done=done, total=len(groups)), done, len(groups))
        place, job = check_place(row, who), folder_of(library, ident, who)
        fit(library, ident, who)
        entry = saved_entry(job)
        if not entry:
            with _heavy:
                entry = fitting.save(job, replace=True)
            (job / "saved.txt").write_text(entry.relative_to(fitting.PLUGINS).as_posix(), encoding="utf-8")
        row = garment(library, ident)
        hidden = under(row, who, place, job)
        for choice in members:
            garments.append(wardrobe.Garment(
                choice["key"], item_name(row, choice, len(members) == 1), job, who=who, place=place, entry=entry,
                model=f"simscc_{ident}_{who}_full", under=hidden,
                picture=variant_picture(library, ident, who, choice["variant"])))
    report(t("progress.tables"))
    with _heavy:
        shutil.rmtree(MOD, ignore_errors=True)
        wardrobe.build(garments, None, game, MOD, WORK, shirts if shirts and shirts.is_dir() else None, "1.0.0",
                       lambda done, total: report(t("progress.textures", done=done, total=total), done, total))
        shutil.rmtree(WORK, ignore_errors=True)
    return len(garments)


def export(library, report=quiet):
    """Creates the mod and puts it in the runner. Returns how many garments, and the copy of the saves."""
    from cc4vi.components import vise  # here: the converter works without the components
    runner = runners.needed()
    vise.check_ready(runner)
    mod_install.check(runner)  # before the work: the game has to be closed
    used = {c["garment"] for c in playable(library)}
    if not used:
        raise Problem("error.nothing_chosen")
    count = build(library, report, runner.packages / "vi_shirt_studio")
    report(t("progress.installing"))
    copies = mod_install.install(MOD, runner)
    with catalog.connect(library) as base, base:
        base.execute("UPDATE garments SET state='ready', state_manual=NULL WHERE state='exported'")
        base.execute("UPDATE garments SET state='exported', state_manual=NULL "
                     f"WHERE id IN ({','.join('?' * len(used))})", tuple(used))
    return count, copies


def remove(library):
    """Takes the mod out of the runner. The library and the chosen variants stay."""
    removed, copies = mod_install.uninstall(runners.needed())
    with catalog.connect(library) as base, base:
        base.execute("UPDATE garments SET state='ready', state_manual=NULL "
                     "WHERE coalesce(state_manual, state)='exported'")
    return removed, copies
