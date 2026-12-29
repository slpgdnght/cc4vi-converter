"""Languages: the same texts in all of them, none missing and none unused by mistake."""
import pathlib
import pickle
import re
import string
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cc4vi import components, localization, runners  # noqa: E402
from cc4vi.converter import bodies, casp, catalog, naming, retouching, wardrobe  # noqa: E402
from cc4vi.localization import Problem, t  # noqa: E402

CODE = pathlib.Path(localization.__file__).parents[1]


def forms(text):
    return text.values() if isinstance(text, dict) else (text,)


def fields(text):
    return {name for form in forms(text) for _, name, _, _ in string.Formatter().parse(form) if name}


class LocalizationTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(localization.use, localization.current())
        localization.use("en")

    def test_every_language_has_the_same_texts(self):
        self.assertEqual(list(localization.languages().items())[:2], [("en", "English"), ("es", "Español")])
        english = localization.catalogue("en")
        for code in localization.languages():
            other = localization.catalogue(code)
            self.assertEqual(other.keys(), english.keys(), code)
            for key, text in english.items():
                self.assertEqual(fields(other[key]), fields(text), f"{code}: {key}")
                self.assertTrue(all(form.strip() for form in forms(other[key])), key)

    def test_every_text_used_exists(self):
        known, starts = localization.catalogue("en"), {k.split(".")[0] for k in localization.catalogue("en")}
        for file in CODE.rglob("*.py"):
            for key in re.findall(r"[\"']@?([a-z_]+\.[a-z_]+)[\"']", file.read_text("utf-8")):
                if key.split(".")[0] in starts and not re.search(r"\.(py|json|txt|png|jpg|html|csv|exe|ini|log|db|npz|mgf|glb|dll|asi|zip|svg|ttpf|zdd)$", key):
                    if key != "other.key":
                        self.assertIn(key, known, file.name)
        built = [f"category.{c}" for c in naming.CATEGORIES] + [f"state.{s}" for s in (*catalog.STATES, "in_mod")]
        built += [f"tool.{n}{end}" for n in retouching.TOOLS for end in ("", "_hint")]
        built += [f"place.{p}" for places in wardrobe.PLACES.values() for p in places]
        built += [f"zone.{z}" for zones in bodies.ZONES.values() for z in zones]
        built += [f"component_state.{s}" for s in components.base.STATES]
        built += [f"component.{c.id}_about" for c in components.ALL]
        built += [f"action.{a}" for a in ("install", "update", "repair", "enable", "restore", "prepare")]
        built += [f"confirm.vise_{a}" for a in ("install", "enable", "restore")]
        for key in built:
            self.assertIn(key, known)

    def test_messages_are_read_in_the_current_language(self):
        stored = localization.dump([["skipped.times", {"number": 3, "why": ["skipped.not_clothing", {"kind": 12}]}]])
        self.assertEqual(localization.read(stored), "3 × not clothing (type 12)")
        error = Problem("error.no_section", who="Jason", place="@place.skirts")
        self.assertIn("skirts", str(error))
        self.assertEqual(pickle.loads(pickle.dumps(error)), error)
        self.assertEqual((t("count.colours", count=1), t("count.colours", count=2)), ("1 colour", "2 colours"))
        localization.use("es")
        self.assertEqual(localization.read(stored), "3 × no es ropa (tipo 12)")
        self.assertIn("faldas", str(error))
        localization.use("xx")  # a language that does not exist: English
        self.assertEqual(localization.current(), "en")

    def test_no_spanish_in_the_code(self):
        for file in (*CODE.rglob("*.py"), *CODE.rglob("*.luau"), *CODE.rglob("*.html")):
            if file.name == "migration.py":  # it has to know the old names
                continue
            for number, line in enumerate(file.read_text("utf-8").splitlines(), 1):
                self.assertNotRegex(line, r"[áéíóúñÁÉÍÓÚÑ¿¡]|\b(prenda|archivo|ajuste|carpeta|cuerpo|juego)s?\b",
                                    f"{file.name}:{number}")

    def test_casp_reasons_are_messages(self):
        for kind in (12, 999):
            self.assertIsInstance(casp.classify(kind)[1], Problem)
        self.assertEqual({a.id for a in runners.ADAPTERS.values() if a.verified}, {"vodka_continued"})


if __name__ == "__main__":
    unittest.main()
