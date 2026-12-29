# Contributing

Thank you for helping. Reports, translations, runners and code are all welcome.

## Before you attach anything
Do not upload files of the game, custom content by other people, or your saves, neither in issues nor in pull requests.
`errors.log` and screenshots may show the name of your Windows user: check them first.

## Setting up
Windows 10 or 11 and Python 3.13:

```
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m cc4vi
.venv\Scripts\python -m unittest discover -s tests
```

From the source code the library is in `data`, which Git ignores. Tests that need the game, the external tools or real
garments are skipped when those are missing. `tests/made_up.py` draws garments by code for the rest.

## What to change where
- **A runner**: copy a file of `cc4vi/runners`, change its name, programs and folders, and add it to `__init__.py`. Set
  `verified = True` only after seeing the clothes in the game with it, and say so in the pull request.
- **A language**: copy `cc4vi/resources/languages/en.json`, translate the values and change `language.name`. It appears in
  Settings on its own.
- **A component**: a class with `status()` and `do()` in `cc4vi/components`, added to `ALL`.
- **The conversion**: read [docs/technical-notes.md](docs/technical-notes.md) first. Some values look arbitrary and are not.

Texts for the user go in the language files, in English and Spanish. Code, comments and documentation are in English.
Contributions are published under GPL-3.0-or-later.
