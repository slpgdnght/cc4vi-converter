"""The notes of the current version, taken from CHANGELOG.md.

  python packaging/release_notes.py [--output notes.md]
  python packaging/release_notes.py --check v1.2.3    fails if the tag is not the version of the program
"""
import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cc4vi import VERSION  # noqa: E402

DOWNLOADS = """
### Which file do I need?
- **CC4VI.Converter.Setup.exe**: the installer. Choose this one if in doubt.
- **CC4VI.Converter.Portable.zip**: runs without installing. Unzip it whole and open `CC4VI Converter.exe`.
- **SHA256SUMS.txt**: to check the downloads. GitHub shows the spaces of the names as dots.
"""


def notes(version):
    text = (ROOT / "CHANGELOG.md").read_text("utf-8")
    found = re.search(rf"^## {re.escape(version)}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not found or not found[1].strip():
        sys.exit(f"CHANGELOG.md says nothing about {version}.")
    return found[1].strip() + "\n" + DOWNLOADS


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", metavar="TAG")
    parser.add_argument("--output", type=pathlib.Path)
    args = parser.parse_args()
    if args.check and args.check != f"v{VERSION}":
        sys.exit(f"The tag is {args.check}, but cc4vi/__init__.py says {VERSION}.")
    text = notes(VERSION)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    elif not args.check:
        print(text)


if __name__ == "__main__":
    main()
