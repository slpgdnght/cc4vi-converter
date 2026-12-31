"""New versions of the converter itself, from the releases of its GitHub project. Only when the user asks."""
import json
import os
import pathlib
import re
import sys

from cc4vi import NAME, VERSION, paths
from cc4vi.components import base
from cc4vi.localization import Problem

PROJECT = "slpgdnght/cc4vi-converter"
PAGE = f"https://github.com/{PROJECT}/releases/latest"
INSTALLER = f"{NAME} Setup.exe".replace(" ", ".")  # GitHub turns the spaces of a file name into dots


def installed():
    """Whether this copy was put there by the installer, which is then the way to update it."""
    return paths.FROZEN and (pathlib.Path(sys.executable).parent / "unins000.exe").is_file()


def newer():
    """The installer of a version newer than this one, as a Release; or None if this one is up to date."""
    with base.open_url(f"https://api.github.com/repos/{PROJECT}/releases/latest") as answer:
        try:
            data = json.load(answer)
            version = data["tag_name"].removeprefix("v")
            if not base.older(VERSION, version):
                return None
            for file in data["assets"]:
                if file["name"] == INSTALLER:
                    kind, _, digest = (file.get("digest") or "").partition(":")
                    if kind != "sha256" or not re.fullmatch(r"[0-9a-f]{64}", digest):
                        raise Problem("error.no_hash", file=file["name"])
                    return base.Release(version, file["browser_download_url"], int(file["size"]), digest)
        except (AttributeError, KeyError, TypeError, json.JSONDecodeError):
            pass
    raise Problem("error.no_release", project=PROJECT)


def start_installer(release, report):
    """Downloads the installer, checks it and opens it. The program has to close so that it can be replaced."""
    target = base.download(release, report)
    try:
        os.startfile(target)
    except OSError as error:
        raise Problem("error.download", said=str(error)) from None
