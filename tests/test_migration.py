"""Moving a made-up project from the old Spanish layout."""
import json
import pathlib
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cc4vi import localization, migration  # noqa: E402
from cc4vi.converter import catalog, mod_install  # noqa: E402

OLD = """
CREATE TABLE archivos (ruta TEXT PRIMARY KEY, tamano INTEGER, fecha INTEGER, estado TEXT, detalle TEXT);
CREATE TABLE prendas (id TEXT PRIMARY KEY, archivo TEXT, original TEXT, creador TEXT, nombre TEXT, categoria TEXT,
    personaje TEXT, variantes INTEGER, triangulos INTEGER, textura TEXT, estado TEXT, detalle TEXT, cuerpo INTEGER,
    muestras TEXT, nombre_manual TEXT, categoria_manual TEXT, estado_manual TEXT, nota TEXT, ajustes TEXT, fichas TEXT);
CREATE TABLE mod (prenda TEXT, variante INTEGER, persona TEXT, clave TEXT UNIQUE, nombre TEXT);
CREATE TABLE colecciones (nombre TEXT PRIMARY KEY, activa INTEGER);
CREATE TABLE coleccion_prendas (coleccion TEXT, prenda TEXT);
INSERT INTO archivos VALUES ('a.package', 5, 6, 'excluido', '13 × no es ropa (tipo 14); algo raro');
INSERT INTO prendas VALUES ('abc', 'a.package', 'a', 'Ana', 'Tee', 'Camisetas / Tops', 'Jason', 3, 9, '1x1', 'Exportada', '',
    6, '[1]', 'Mi camiseta', 'Chaquetas / Abrigos', NULL, 'mi nota', '{"jason": {"size": 1.1}}', '["0A"]');
INSERT INTO mod VALUES ('abc', 1, 'jason', 'purity', NULL);
INSERT INTO colecciones VALUES ('Verano', 0);
INSERT INTO coleccion_prendas VALUES ('Verano', 'abc');
"""


class MigrationTest(unittest.TestCase):
    def test_everything_arrives(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            job, home = root / "biblioteca/ajustes/abc/jason", r"C:\Games\my en runner"
            files = {job / "ajuste.json": '{"sello": "s", "notas": ["n"]}', job / "prenda.glb": "g", job / "dibujo_01.png": "d",
                     job / "guardada.txt": r"D:\x\referencia\plugins\modmee_garments\library\jason\tee-1",
                     job.parent / "retoques_jason.npz": "r", root / "biblioteca/prendas/abc/portada.jpg": "p",
                     root / "biblioteca/informe.csv": "", root / "referencia/cuerpos/jason.npz": "c",
                     root / "herramientas/x/x.exe": "x", root / "instalacion/partidas/1/save": "s",
                     root / "instalacion/sims-cc-en-vodka.txt": f"# Añadido el 2026-12-29 16:00 en {home}\\packages\\sims_cc\nff  a.txt\n",
                     root / "configuracion.json": json.dumps({"juego": "D:/g", "vodka": home, "fisico": {"jason": {"peso/Brazos": .3}}})}
            for file, text in files.items():
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(text, encoding="utf-8")
            base = sqlite3.connect(root / "biblioteca/biblioteca.db")
            base.executescript(OLD)
            base.close()

            self.assertTrue(migration.migrate(root))
            self.assertFalse(migration.migrate(root))  # nothing left to do
            job = root / "library/fits/abc/jason"
            self.assertEqual(json.loads((job / "fit.json").read_text()), {"stamp": "s", "notes": ["n"]})
            self.assertEqual((job / "saved.txt").read_text(), "modmee_garments/library/jason/tee-1")
            for file in (job / "garment.glb", job / "print_01.png", job.parent / "retouch_jason.npz",
                         root / "library/garments/abc/cover.jpg", root / "reference/bodies/jason.npz", root / "tools/x/x.exe",
                         root / "install/saves/1/save", root / "install/before-cc4vi/biblioteca.db"):
                self.assertTrue(file.is_file(), file)
            self.assertIn("ff  a.txt", mod_install.listing_of(home, root / "install").read_text("utf-8"))
            self.assertEqual(json.loads((root / "settings.json").read_text("utf-8")), {
                "game_folder": "D:/g", "runner": "vodka_continued", "runner_folders": {"vodka_continued": home},
                "physique": {"jason": {"weight/arms": .3}}})
            with catalog.connect(root / "library") as base:
                row, = catalog.garments_of(base)
                kept = [tuple(r) for r in base.execute("SELECT * FROM mod")]
                file, = base.execute("SELECT * FROM files")
                said = localization.read(file["detail"])
            self.assertEqual((row["name"], row["category"], row["state"], row["note"], row["adjustments"]),
                             ("Mi camiseta", "coats", "exported", "mi nota", '{"jason": {"size": 1.1}}'))
            self.assertEqual(kept, [("abc", 1, "jason", "purity", None)])
            self.assertEqual((file["state"], said), ("excluded", "13 × not clothing (type 14) · algo raro"))
            self.assertEqual(catalog.collections_of(root / "library"), [{"name": "Verano", "active": False, "garments": {"abc"}}])

    def test_gathers_everything_in_data(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder).resolve()
            for name in ("library/fits/a/fit.json", "tools/x.exe", "install/saves/1/save", "a.package", "settings.json"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(name)
            with catalog.connect(root / "library") as base, base:
                for name in ("a.package", "gone.package"):
                    base.execute("INSERT INTO files VALUES (?,1,1,'clothing','')", (str(root / name),))
            self.assertTrue(migration.gather(root))
            self.assertFalse(migration.gather(root))
            self.assertEqual([p.name for p in root.iterdir()], ["data"])
            for name in ("library/fits/a/fit.json", "tools/x.exe", "install/saves/1/save", "settings.json"):
                self.assertEqual((root / "data" / name).read_text(), name)
            with catalog.connect(root / "data/library") as base:
                kept = {r[0] for r in base.execute("SELECT path FROM files")}
            self.assertEqual(kept, {str(root / "data/packages/a.package"), str(root / "gone.package")})

    def test_new_project_is_left_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertFalse(migration.migrate(pathlib.Path(folder)))
            self.assertEqual(list(pathlib.Path(folder).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
