"""Texts of the program. Each language is one JSON file in `resources/languages`: adding a file adds the language.

`t("key", name=value)` gives the text in the current language, or in English if it lacks that key.
A value "@other.key" is translated too, and a list [key, values] is a message inside another.
"""
import json

from cc4vi import paths

FOLDER = paths.RESOURCES / "languages"
DEFAULT = "en"
_catalogues = {}
_current = DEFAULT


def catalogue(language):
    if language not in _catalogues:
        _catalogues[language] = json.loads((FOLDER / f"{language}.json").read_text("utf-8"))
    return _catalogues[language]


def languages():
    """{"en": "English"...}, the default one first."""
    codes = sorted((p.stem for p in FOLDER.glob("*.json")), key=lambda code: (code != DEFAULT, code))
    return {code: catalogue(code)["language.name"] for code in codes}


def current():
    return _current


def use(language):
    global _current
    _current = language if (FOLDER / f"{language}.json").is_file() else DEFAULT


def known(key):
    return key in catalogue(DEFAULT)


def t(key, **values):
    text = catalogue(_current).get(key) or catalogue(DEFAULT).get(key)
    if text is None:
        return key
    if isinstance(text, dict):  # singular and plural
        text = text["one" if values.get("count") == 1 else "other"]
    return text.format(**{name: _value(value) for name, value in values.items()})


def said(value):
    """A name that may be a key of its own ("@runner.other")."""
    return _value(value)


def _value(value):
    if isinstance(value, str) and value.startswith("@") and known(value[1:]):
        return t(value[1:])
    if isinstance(value, (list, tuple)) and len(value) == 2 and known(value[0]):
        return t(value[0], **value[1])
    return value


class Problem(ValueError):
    """Something the user has to know. It is stored as key and values, and read in the current language."""

    def __init__(self, key, **values):
        super().__init__(key)
        self.key, self.values = key, values

    @property
    def data(self):
        return [self.key, self.values]

    def __str__(self):
        return t(self.key, **self.values)

    def __reduce__(self):  # it travels between processes
        return _again, (self.key, self.values)

    def __eq__(self, other):
        return isinstance(other, Problem) and str(self.data) == str(other.data)

    def __hash__(self):
        return hash(str(self.data))


def _again(key, values):
    return Problem(key, **values)


def message(error):
    """[key, values] of any error, to store it."""
    return error.data if isinstance(error, Problem) else ["error.other", {"said": str(error) or type(error).__name__}]


def dump(messages):
    """Several [key, values] as the text kept in the library."""
    return json.dumps(messages, ensure_ascii=False) if messages else ""


def read(stored, joint=" · "):
    """What `dump` stored, in the current language."""
    return joint.join(t(key, **values) for key, values in json.loads(stored)) if stored else ""
