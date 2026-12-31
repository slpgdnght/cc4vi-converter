"""Clothing library: imports folders of .package files, sorts them and creates a gallery.

  python -m cc4vi.converter.catalog import <files or folders>
  python -m cc4vi.converter.catalog edit <garment> --name "..." --category tops --state ready --note "..."
  python -m cc4vi.converter.catalog list

The .package files are never changed. Changes made by hand survive a new import.
"""
import argparse
import collections
import contextlib
import csv
import hashlib
import json
import os
import pathlib
import shutil
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed

from cc4vi import localization, paths
from cc4vi.converter import casp, convert, dbpf, geom, naming, preview, textures
from cc4vi.localization import Problem, message, t

LIBRARY = paths.LIBRARY
DATABASE = "library.db"
WORKERS = 4  # each process takes a few hundred MB
STATES = ("pending", "processing", "needs_fixes", "ready", "exported", "error")  # shown as `state.<id>`
SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    path TEXT PRIMARY KEY, size INTEGER, modified INTEGER, state TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS garments (
    id TEXT PRIMARY KEY, file TEXT, original TEXT, creator TEXT, name TEXT, category TEXT,
    characters TEXT, variants INTEGER, triangles INTEGER, texture TEXT, state TEXT, detail TEXT,
    body INTEGER, shown TEXT,
    name_manual TEXT, category_manual TEXT, state_manual TEXT, note TEXT,
    records TEXT, adjustments TEXT);
CREATE TABLE IF NOT EXISTS mod (
    garment TEXT, variant INTEGER, who TEXT, key TEXT UNIQUE, name TEXT,
    PRIMARY KEY (garment, variant, who));
CREATE TABLE IF NOT EXISTS collections (name TEXT PRIMARY KEY COLLATE NOCASE, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS collection_garments (
    collection TEXT COLLATE NOCASE REFERENCES collections(name) ON UPDATE CASCADE ON DELETE CASCADE, garment TEXT,
    PRIMARY KEY (collection, garment));
"""
MANUAL = {"name": "name_manual", "category": "category_manual", "state": "state_manual", "note": "note"}


@contextlib.contextmanager
def connect(library):
    library.mkdir(parents=True, exist_ok=True)
    with contextlib.closing(sqlite3.connect(library / DATABASE)) as base:
        base.row_factory = sqlite3.Row
        base.execute("PRAGMA foreign_keys=ON")
        base.executescript(SCHEMA)
        yield base


def packages(sources):
    found = {}
    for source in sources:
        if source.is_dir():
            files = (p for p in source.rglob("*") if p.suffix.lower() == ".package")
        elif source.is_file():
            files = [source]
        else:
            raise Problem("error.not_found", path=str(source))
        found.update((p.resolve(), None) for p in files)
    return sorted(found)


def meshes_in(path):
    """Keys of the meshes in a file: some CC brings only colours and the mesh comes in another."""
    try:
        with open(path, "rb") as f:
            return [(e.type, e.group, e.instance) for e in dbpf.read_index(f) if e.type == dbpf.GEOM]
    except (ValueError, OSError):
        return []  # the error is told when that file is imported


def read(path, elsewhere, target):
    """Reads a .package. Returns its garments and what was left out, and saves the views in `target`."""
    skipped, groups = collections.Counter(), collections.defaultdict(list)
    with open(path, "rb") as f:
        entries = {(e.type, e.group, e.instance): e for e in dbpf.read_index(f)}

        def load(key):
            if key in entries:
                return dbpf.read_resource(f, entries[key])
            if key not in elsewhere and key[0] == dbpf.GEOM:
                raise Problem("error.recolour_cc" if key[1] >> 31 else "error.recolour_official", mesh=f"{key[2]:016X}")
            if key not in elsewhere:
                raise Problem("error.missing_texture", texture=f"{key[2]:016X}")
            with open(elsewhere[key], "rb") as other:
                found = {(e.type, e.group, e.instance): e for e in dbpf.read_index(other)}
                return dbpf.read_resource(other, found[key])

        for key in entries:
            if key[0] != dbpf.CASP:
                continue
            try:
                part = casp.parse(load(key))
                part = part._replace(body_type=naming.worn_on_top(part.body_type, part.name, path.stem))
            except ValueError as error:
                skipped[json.dumps(message(error))] += 1
                continue
            state, kind = casp.classify(part.body_type)
            if state != "clothing":
                skipped[json.dumps(kind.data)] += 1
            elif not part.age_gender & 0x70:
                skipped[json.dumps(["skipped.children", {}])] += 1
            else:
                level = min(part.lods) if part.lods else None
                groups[part.body_type, tuple(part.lods.get(level, ()))].append((key[2], part))
        garments = [garment(path, body, keys, members, load, target)
                    for (body, keys), members in groups.items()]
    if not garments and not skipped:
        skipped[json.dumps(["skipped.no_garments", {}])] += 1
    return garments, dict(skipped)


def garment(path, body, keys, members, load, target):
    members.sort(key=lambda m: m[1].name)  # the same order as convert.py
    ids = sorted(f"{instance:016X}" for instance, _ in members)
    # It depends on the contents, not the file: a copy with another name gives the same garment.
    ident = hashlib.sha256(" ".join(ids).encode()).hexdigest()[:12]
    tags = frozenset().union(*(part.tags for _, part in members))
    who = 0
    for _, part in members:
        who |= part.age_gender
    author = naming.creator(members[0][1].name, path.stem)
    kind = naming.category(body, tags, path.stem)
    row = {"id": ident, "file": str(path), "original": path.stem, "creator": author, "body": body,
           "name": naming.commercial(path.stem, author, kind), "category": kind,
           "characters": "/".join(n for bit, n in ((0x1000, "Jason"), (0x2000, "Lucia")) if who & bit),
           "variants": len(members), "triangles": 0, "texture": "", "state": "pending",
           "detail": "", "shown": "[]", "records": json.dumps([f"{i:016X}" for i, _ in members])}
    problems, shown = [], []
    folder = target / ident
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    try:
        if not keys:
            raise Problem("error.no_mesh")
        position, normal, uv, _, faces = convert.merge([geom.parse(load(k)) for k in keys])
        seen = None
        for number, (_, part) in enumerate(members, 1):
            try:
                if part.diffuse is None:
                    raise Problem("error.no_texture")
                image = textures.decode(part.diffuse[0], load(part.diffuse))
                if seen is None:
                    kept = convert.visible_faces(uv, faces, image)
                    if not len(kept):
                        raise Problem("error.transparent")
                    kept, *cloth = convert.compact(kept, position, normal, uv)
                    seen = preview.trace(*cloth, kept, image, 960)
                    row |= {"triangles": len(kept), "texture": f"{image.width}x{image.height}"}
                view = preview.paint(seen, image)
                if not shown:
                    view.resize((960, 480), 1).save(folder / "cover.jpg", quality=88)
                view.crop((0, 0, 960, 960)).resize((240, 240), 1).save(folder / f"{number:02d}.jpg", quality=85)
                shown.append(number)
            except (ValueError, OSError) as error:
                problems.append(["error.variant", {"number": number, "why": message(error)}])
        if not shown:
            why = problems[0] if problems else ["error.no_variants", {}]
            raise Problem(why[0], **why[1])
        if problems:
            row |= {"state": "needs_fixes", "detail": localization.dump(problems[:5])}
    except ValueError as error:
        row |= {"state": "error", "detail": localization.dump([message(error)])}
    row["shown"] = json.dumps(shown)
    return row


def import_all(sources, library, report=lambda text, done, total, warning: print(text)):
    """Imports what is new or changed. Returns how many files there were and how many were read."""
    with connect(library) as base:
        files = packages(sources)
        known = {r["path"]: r for r in base.execute("SELECT * FROM files")}
        fresh = []
        for path in files:
            facts, old = path.stat(), known.get(str(path))
            if not old or old["state"] == "error" or (old["size"], old["modified"]) != (facts.st_size, facts.st_mtime_ns):
                fresh.append((path, facts))
        if fresh:
            elsewhere = {key: path for path in files for key in meshes_in(path)}
            with ProcessPoolExecutor(min(WORKERS, len(fresh))) as pool:
                jobs = {pool.submit(read, path, elsewhere, library / "garments" / f".{number}"): (path, facts, number)
                        for number, (path, facts) in enumerate(fresh)}
                for done, job in enumerate(as_completed(jobs), 1):
                    path, facts, number = jobs[job]
                    work = library / "garments" / f".{number}"
                    try:
                        garments, skipped = job.result()
                        state = "clothing" if garments else "excluded"
                        detail = [["skipped.times", {"number": n, "why": json.loads(why)}] for why, n in skipped.items()]
                    except Exception as error:  # a damaged file does not stop the others
                        garments, state, detail = [], "error", [message(error)]
                    with base:
                        for row in garments:
                            note = store(base, row)
                            detail += [note] if note else []
                            if not note:
                                final = library / "garments" / row["id"]
                                shutil.rmtree(final, ignore_errors=True)
                                os.replace(work / row["id"], final)
                        base.execute("REPLACE INTO files VALUES (?,?,?,?,?)",
                                     (str(path), facts.st_size, facts.st_mtime_ns, state, localization.dump(detail)))
                    shutil.rmtree(work, ignore_errors=True)
                    said = localization.read(localization.dump(detail))
                    report(f"{path.name}: " + (", ".join(f"{g['name']} ({g['variants']})" for g in garments)
                                               or t(f"file_state.{state}")) + (f" ({said})" if said else ""),
                           done, len(fresh), bool(said))
        publish(base, library)
    return len(files), len(fresh)


def store(base, row):
    """Stores a garment. If it is already there from another file, it is not repeated and the warning is returned."""
    old = base.execute("SELECT * FROM garments WHERE id=?", (row["id"],)).fetchone()
    if old and old["file"] != row["file"] and pathlib.Path(old["file"]).is_file():
        return ["skipped.duplicate", {"file": pathlib.Path(old["file"]).name}]
    taken = {(r["name_manual"] or r["name"]).lower()
             for r in base.execute("SELECT * FROM garments WHERE id<>?", (row["id"],))}
    row = {**row, "name": naming.unique(row["name"], taken)}
    names = ",".join(row)
    base.execute(f"INSERT INTO garments ({names}) VALUES ({','.join('?' * len(row))}) ON CONFLICT(id) DO UPDATE SET "
                 + ",".join(f"{n}=excluded.{n}" for n in row if n != "id"), tuple(row.values()))
    return None


def garments_of(base):
    """The garments with the changes made by hand already applied. `detail` is read with `localization.read`."""
    out = []
    for r in base.execute("SELECT * FROM garments"):
        row = {k: r[k] for k in r.keys() if not k.endswith("_manual")}
        for field in ("name", "category", "state"):
            row[field] = r[f"{field}_manual"] or row[field]
        out.append(row)
    order = {c: i for i, c in enumerate(naming.CATEGORIES)}
    return sorted(out, key=lambda r: (order.get(r["category"], 99), r["name"].lower()))


def edit(library, wanted, **changes):
    """Changes a garment by its id or its name. An empty value goes back to the automatic one."""
    with connect(library) as base:
        rows = garments_of(base)
        found = [r for r in rows if wanted in (r["id"], r["name"])]
        if len(found) != 1:
            raise Problem("error.no_such_garment", name=wanted)
        if changes.get("category") and changes["category"] not in naming.CATEGORIES:
            raise Problem("error.not_one_of", options=", ".join(naming.CATEGORIES))
        if changes.get("state") and changes["state"] not in STATES:
            raise Problem("error.not_one_of", options=", ".join(STATES))
        name = changes.get("name")
        if name and any(r["name"].lower() == name.lower() and r["id"] != found[0]["id"] for r in rows):
            raise Problem("error.name_taken", name=name)
        with base:
            for field, value in changes.items():
                if value is not None:
                    base.execute(f"UPDATE garments SET {MANUAL[field]}=? WHERE id=?", (value or None, found[0]["id"]))
        publish(base, library)


def collections_of(library):
    """The collections: name, whether they go to the game and which garments they hold."""
    with connect(library) as base:
        found = [{"name": r["name"], "active": bool(r["active"]), "garments": set()}
                 for r in base.execute("SELECT * FROM collections ORDER BY name")]
        for group in found:
            group["garments"] = {r["garment"] for r in base.execute(
                "SELECT garment FROM collection_garments WHERE collection=?", (group["name"],))}
    return found


def set_collection(library, name, new_name=None, active=None):
    """Creates a collection, renames it, or turns it on or off for the game."""
    wanted = (name if new_name is None else new_name).strip()
    if not wanted:
        raise Problem("error.collection_name")
    try:
        with connect(library) as base, base:
            if new_name is not None:
                base.execute("UPDATE collections SET name=? WHERE name=?", (wanted, name))
            elif active is not None:
                base.execute("UPDATE collections SET active=? WHERE name=?", (int(active), name))
            else:
                base.execute("INSERT INTO collections (name) VALUES (?)", (wanted,))
    except sqlite3.IntegrityError:
        raise Problem("error.collection_taken", name=wanted) from None


def delete_collection(library, name):
    """Deletes the collection. Its garments stay in the library."""
    with connect(library) as base, base:
        base.execute("DELETE FROM collections WHERE name=?", (name,))


def collect(library, name, idents, inside=True):
    order = ("INSERT OR IGNORE INTO collection_garments VALUES (?,?)" if inside
             else "DELETE FROM collection_garments WHERE collection=? AND garment=?")
    with connect(library) as base, base:
        base.executemany(order, [(name, ident) for ident in idents])


def publish(base, library):
    """Writes the report (report.csv) and the gallery (gallery.html), in the current language."""
    say = localization.read
    rows = [{**r, "category": t(f"category.{r['category']}"), "state": t(f"state.{r['state']}"), "detail": say(r["detail"]),
             "alert": r["state"] in ("error", "needs_fixes")} for r in garments_of(base)]
    files = [dict(r) for r in base.execute("SELECT * FROM files ORDER BY path")]
    columns = ["name", "category", "characters", "variants", "state", "detail", "note", "creator",
               "original", "triangles", "texture", "id", "file"]
    with open(library / "report.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, columns, delimiter=";", extrasaction="ignore")
        writer.writerow({c: t(f"column.{c}") for c in columns})
        writer.writerows(rows)
        for file in files:
            if file["state"] != "clothing" or file["detail"]:
                writer.writerow({"state": t(f"file_state.{file['state']}"), "detail": say(file["detail"]),
                                 "original": pathlib.Path(file["path"]).stem, "file": file["path"]})
    data = {"garments": [{**r, "file": pathlib.Path(r["file"]).name, "shown": json.loads(r["shown"])}
                        for r in rows],
            "aside": [{"file": pathlib.Path(f["path"]).name, "state": t(f"file_state.{f['state']}"), "detail": say(f["detail"])}
                      for f in files if f["state"] != "clothing" or f["detail"]],
            "categories": [t(f"category.{c}") for c in naming.CATEGORIES],
            "text": {k[8:]: t(k) for k in localization.catalogue("en") if k.startswith("gallery.")},
            "language": localization.current()}
    page = (paths.RESOURCES / "gallery.html").read_text("utf-8")
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    (library / "gallery.html").write_text(page.replace("/*DATA*/null", text), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--library", type=pathlib.Path, default=LIBRARY)
    orders = parser.add_subparsers(dest="order", required=True)
    orders.add_parser("import").add_argument("source", type=pathlib.Path, nargs="+")
    change = orders.add_parser("edit")
    change.add_argument("garment")
    for field in MANUAL:
        change.add_argument(f"--{field}")
    orders.add_parser("list")
    args = parser.parse_args()
    try:
        if args.order == "import":
            total, read_now = import_all(args.source, args.library, lambda text, *_: print(text, flush=True))
            print(f"{total} files, {read_now} read now and {total - read_now} unchanged")
            print(f"Gallery: {args.library.resolve() / 'gallery.html'}")
        elif args.order == "edit":
            edit(args.library, args.garment, **{f: getattr(args, f) for f in MANUAL})
        else:
            with connect(args.library) as base:
                rows = garments_of(base)
            for r in rows:
                print(r["id"], r["category"], r["name"], f"{r['variants']} variants", r["state"], sep=" | ")
    except ValueError as error:
        sys.exit(f"Error: {error}")


if __name__ == "__main__":
    main()
