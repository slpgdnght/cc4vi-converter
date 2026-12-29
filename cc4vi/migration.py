"""Moves what earlier versions left next to the program to the data folder.

`migrate` turns a project made before CC4VI Converter (in Spanish) into the layout of 1.0.0, and `gather` takes that to
`data`. Only when running from the source code: no earlier version was distributed.

They run by themselves at start and do nothing if there is nothing to move. Files are moved, never changed, and what is
already installed in the runner is not touched. The old database and settings stay in `install/before-cc4vi`.
"""
import hashlib
import json
import os
import pathlib
import re
import shutil
import sqlite3

from cc4vi import paths
from cc4vi.converter import catalog, mod_install
from cc4vi.localization import dump

FOLDERS = {"herramientas": "tools", "referencia": "reference", "salida": "output", "instalacion": "install",
           "biblioteca": "library"}
INSIDE = {"reference/cuerpos": "reference/bodies", "reference/rutas-del-juego.txt": "reference/game-paths.txt",
          "output/resumen.png": "output/summary.png", "install/partidas": "install/saves",
          "install/modmee-en-vodka.txt": "install/modmee-in-vodka.txt",
          "library/prendas": "library/garments", "library/ajustes": "library/fits"}
NAMES = {"portada.jpg": "cover.jpg", "prenda.glb": "garment.glb", "dibujo.png": "print.png", "dibujo": "print",
         "guardada.txt": "saved.txt", "ajuste.json": "fit.json", "vista.png": "view.png"}
PREFIXES = {"dibujo_": "print_", "retoques_": "retouch_", "variante_": "variant_"}
CATEGORIES = {"Camisetas / Tops": "tops", "Pantalones / Shorts": "pants", "Chaquetas / Abrigos": "coats",
              "Vestidos": "dresses", "Faldas": "skirts", "Calzado": "shoes", "Otras categorías": "other",
              "Otras prendas": "other"}
STATES = {"Pendiente": "pending", "Procesando": "processing", "Requiere correcciones": "needs_fixes",
          "Lista para exportar": "ready", "Exportada": "exported", "Error": "error"}
FILE_STATES = {"ropa": "clothing", "excluido": "excluded", "error": "error"}
PHYSIQUE = {"peso": "weight", "musculo": "muscle", "Cintura": "waist", "Caderas": "hips", "Pecho y espalda": "torso",
            "Brazos": "arms", "Piernas": "legs", "Hombros": "shoulders", "Abdomen": "abdomen", "Glúteos": "glutes"}
DETAILS = (  # what the old version said, and how it is kept now
    (r"no es ropa \(tipo (\d+)\)", lambda m: ["skipped.not_clothing", {"kind": int(m[1])}]),
    (r"Falta la malla (\w{16}): es un recolor de otro CC.*", lambda m: ["error.recolour_cc", {"mesh": m[1]}]),
    (r"Falta la malla (\w{16}): es un recolor de una prenda oficial.*", lambda m: ["error.recolour_official", {"mesh": m[1]}]),
    (r"Falta la malla (\w{16}).*", lambda m: ["error.recolour_cc", {"mesh": m[1]}]),
    (r"Falta la textura (\w{16}).*", lambda m: ["error.missing_texture", {"texture": m[1]}]),
    (r"duplicada de (.+)", lambda m: ["skipped.duplicate", {"file": m[1]}]),
    (r"no contiene prendas", lambda m: ["skipped.no_garments", {}]),
    (r"ropa infantil.*", lambda m: ["skipped.children", {}]))
KEPT = "install/before-cc4vi"
MOVED = ("library", "output", "reference", "tools", "install", "settings.json", "errors.log")  # into `data`


def needed(root=paths.ROOT):
    return (root / "configuracion.json").is_file() or any((root / old).is_dir() for old in FOLDERS)


def migrate(root=paths.ROOT):
    """Returns whether there was anything to move. It can be repeated if it stops halfway."""
    if not needed(root):
        return False
    for old, new in FOLDERS.items():
        move(root / old, root / new)
    for old, new in INSIDE.items():
        move(root / old, root / new)
    for tree in (root / "library", root / "output"):
        rename_files(tree)
    if (root / "install/sims-cc-en-vodka.txt").is_file():
        move_listing(root)
    if (root / "library/biblioteca.db").is_file():
        move_database(root)
    if (root / "configuracion.json").is_file():
        move_settings(root)
    for name in ("biblioteca.html", "informe.csv"):  # generated: they are written again with their new names
        (root / "library" / name).unlink(missing_ok=True)
    return True


def gather(root=paths.ROOT, data=None):
    """Takes the folders of 1.0.0 to `data`. Returns whether there was anything to move; it can be repeated."""
    data = data or root / "data"
    if not (root / "library").is_dir() and not (root / "settings.json").is_file():
        return False
    for package in root.glob("*.package"):
        move(package, data / "packages" / package.name)
    for name in MOVED[1:-2]:
        move(root / name, data / name)
    move(root / "library", data / "library")
    if (data / "library" / catalog.DATABASE).is_file():
        with catalog.connect(data / "library") as base, base:
            for table, column in (("files", "path"), ("garments", "file")):
                for (old,) in base.execute(f"SELECT {column} FROM {table}").fetchall():
                    new = data / "packages" / pathlib.Path(old).name
                    if pathlib.Path(old).parent == root and new.is_file():
                        base.execute(f"UPDATE {table} SET {column}=? WHERE {column}=?", (str(new), old))
    for name in MOVED[-2:]:  # the last ones: until then, a move cut halfway is taken up again
        move(root / name, data / name)
    return True


def move(old, new):
    if not old.exists():
        return
    if not new.exists():
        new.parent.mkdir(parents=True, exist_ok=True)
        old.rename(new)
    elif old.is_dir() and new.is_dir():  # both exist: only what is missing is moved, nothing is overwritten
        for part in list(old.iterdir()):
            move(part, new / part.name)
        if not any(old.iterdir()):
            old.rmdir()


def rename_files(tree):
    for file in sorted(tree.rglob("*"), key=lambda p: -len(p.parts)):  # from the inside out
        new = NAMES.get(file.name)
        for old, fresh in PREFIXES.items():
            if not new and re.fullmatch(re.escape(old) + r"(\d+\.\w+|jason\.npz|lucia\.npz)", file.name):
                new = fresh + file.name[len(old):]
        if new:
            move(file, file.with_name(new))
    for record in tree.glob("fits/*/*/fit.json"):
        facts = json.loads(record.read_text("utf-8"))
        if "sello" in facts:
            write(record, json.dumps({"stamp": facts["sello"], "notes": facts["notas"]}, ensure_ascii=False))
    for note in tree.glob("fits/*/*/saved.txt"):  # it was an absolute path
        tail = re.search(r"modmee_garments[\\/].+", note.read_text("utf-8").strip())
        if tail:
            write(note, tail[0].replace("\\", "/"))


def move_listing(root):
    old = root / "install/sims-cc-en-vodka.txt"
    text = old.read_text("utf-8")
    place = re.search(r"^# .+? en (.+)[\\/]packages[\\/]sims_cc", text)
    if place:
        new = mod_install.listing_of(pathlib.Path(place[1]), root / "install")
        if not new.exists():
            write(new, text)
    keep(root, old)


def message(text):
    """An old detail as messages. What is not recognised is kept as it was."""
    out = []
    for part in filter(None, re.split(r"; | · ", text or "")):
        times = re.fullmatch(r"(\d+) × (.+)", part)
        said = times[2] if times else part
        found = next((make(m) for pattern, make in DETAILS if (m := re.fullmatch(pattern, said))), ["error.other", {"said": said}])
        out.append(["skipped.times", {"number": int(times[1]), "why": found}] if times else found)
    return dump(out)


def move_database(root):
    old, new = root / "library/biblioteca.db", root / "library" / catalog.DATABASE
    fresh = root / "library-new"
    shutil.rmtree(fresh, ignore_errors=True)
    source = sqlite3.connect(old)
    source.row_factory = sqlite3.Row
    has = {r[0] for r in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    rows = lambda table: source.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall() if table in has else []
    with catalog.connect(fresh) as base, base:
        for r in rows("archivos"):
            base.execute("INSERT INTO files VALUES (?,?,?,?,?)", (
                r["ruta"], r["tamano"], r["fecha"], FILE_STATES.get(r["estado"], "error"), message(r["detalle"])))
        for r in rows("prendas"):
            keys = r.keys()
            base.execute(f"INSERT INTO garments VALUES ({','.join('?' * 20)})", (
                r["id"], r["archivo"], r["original"], r["creador"], r["nombre"], CATEGORIES.get(r["categoria"], "other"),
                r["personaje"], r["variantes"], r["triangulos"], r["textura"], STATES.get(r["estado"], "pending"),
                message(r["detalle"]), r["cuerpo"], r["muestras"], r["nombre_manual"],
                CATEGORIES.get(r["categoria_manual"]), STATES.get(r["estado_manual"]), r["nota"],
                r["fichas"] if "fichas" in keys else None, r["ajustes"] if "ajustes" in keys else None))
        for r in rows("mod"):
            base.execute("INSERT INTO mod VALUES (?,?,?,?,?)", tuple(r))
        for r in rows("colecciones"):
            base.execute("INSERT INTO collections VALUES (?,?)", tuple(r))
        for r in rows("coleccion_prendas"):
            base.execute("INSERT INTO collection_garments VALUES (?,?)", tuple(r))
    source.close()
    if new.exists():
        keep(root, new)
    os.replace(fresh / catalog.DATABASE, new)
    shutil.rmtree(fresh)
    keep(root, old)


def move_settings(root):
    old, new = root / "configuracion.json", root / "settings.json"
    before = json.loads(old.read_text("utf-8"))
    after = json.loads(new.read_text("utf-8")) if new.is_file() else {}
    if before.get("juego"):
        after.setdefault("game_folder", before["juego"])
    if before.get("vodka"):  # the only runner the old version knew
        after.setdefault("runner", "vodka_continued")
        after.setdefault("runner_folders", {"vodka_continued": before["vodka"]})
    after.setdefault("physique", {who: {"/".join(PHYSIQUE.get(p, p) for p in key.split("/")): value
                                        for key, value in body.items()} for who, body in before.get("fisico", {}).items()})
    write(new, json.dumps(after, ensure_ascii=False, indent=2) + "\n")
    keep(root, old)


def keep(root, file):
    """Puts an old file aside, without overwriting a previous one."""
    place, number = root / KEPT / file.name, 1
    place.parent.mkdir(parents=True, exist_ok=True)
    while place.exists():
        if hashlib.sha256(place.read_bytes()).digest() == hashlib.sha256(file.read_bytes()).digest():
            file.unlink()
            return
        number += 1
        place = place.with_name(f"{file.stem}-{number}{file.suffix}")
    file.rename(place)


def write(file, text):
    fresh = file.with_name(file.name + ".new")
    fresh.write_text(text, encoding="utf-8")
    os.replace(fresh, file)
