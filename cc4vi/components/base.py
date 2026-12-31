"""What every component shares: its status, safe downloads and safe writing."""
import hashlib
import json
import os
import pathlib
import re
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from typing import NamedTuple

from cc4vi import paths
from cc4vi.localization import Problem, t

DOWNLOADS = paths.RECORDS / "downloads"
RELEASES = paths.RECORDS / "releases.json"
AGENT = "CC4VI-Converter"
# States, from best to worst: `working` was seen in the game's own log; `ready` means the files were verified.
STATES = ("working", "ready", "outdated", "disabled", "damaged", "missing", "blocked")


class Status(NamedTuple):
    state: str
    version: str = ""
    latest: str = ""
    facts: tuple = ()    # [key, values] messages for the user
    actions: tuple = ()  # what can be done now: install, update, repair, enable, restore


class Release(NamedTuple):
    version: str
    url: str
    size: int
    sha256: str


class Component:
    id = ""
    name = ""

    def status(self):
        raise NotImplementedError

    def look(self):
        """Asks its official page for the newest version and remembers it. Only when the user asks."""

    def do(self, action, report):
        raise NotImplementedError


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def number(version):
    """'v1.2.1' -> (1, 2, 1), to compare versions."""
    return tuple(int(n) for n in re.findall(r"\d+", version)[:4])


def older(version, than):
    return bool(version and than) and number(version) < number(than)


def open_url(url):
    if not url.startswith("https://"):
        raise Problem("error.download", said=url)
    context = ssl.create_default_context()
    # Python 3.13 also rejects root certificates that Windows accepts, as those that many antivirus programs add.
    context.verify_flags &= ~ssl.VERIFY_X509_STRICT
    try:
        return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=30,
                                      context=context)
    except (urllib.error.URLError, OSError) as error:
        reason = getattr(error, "reason", error)
        if isinstance(reason, ssl.SSLCertVerificationError):
            return open_with_windows(url)
        raise Problem("error.download", said=str(reason)) from None


def open_with_windows(url):
    """The same, with the curl that comes with Windows: it checks certificates as the rest of the system does, and
    gets from Microsoft the ones this computer does not have yet."""
    curl = pathlib.Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32/curl.exe"
    file = tempfile.TemporaryFile()
    try:
        done = subprocess.run([str(curl), "--silent", "--show-error", "--fail", "--location", "--proto", "=https",
                               "--proto-redir", "=https", "--user-agent", AGENT, "--connect-timeout", "30",
                               "--max-time", "600", url], stdout=file, stderr=subprocess.PIPE,
                              stdin=subprocess.DEVNULL, timeout=620, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as error:
        file.close()
        raise Problem("error.download", said=str(error)) from None
    if done.returncode:
        file.close()
        raise Problem("error.download", said=done.stderr.decode("utf-8", "replace").strip()[-300:])
    file.seek(0)
    return file


def release(repository, asset):
    """The newest release of a GitHub project: the file whose name matches `asset`, with its published hash."""
    with open_url(f"https://api.github.com/repos/{repository}/releases/latest") as answer:
        try:
            data = json.load(answer)
            for file in data["assets"]:
                found = re.fullmatch(asset, file["name"])
                if found:
                    kind, _, digest = (file.get("digest") or "").partition(":")
                    if kind != "sha256" or not re.fullmatch(r"[0-9a-f]{64}", digest):
                        raise Problem("error.no_hash", file=file["name"])
                    return Release(found[1], file["browser_download_url"], int(file["size"]), digest)
        except (KeyError, TypeError, json.JSONDecodeError):
            pass
    raise Problem("error.no_release", project=repository)


def remember(ident, found):
    known = known_releases()
    known[ident] = list(found)
    RELEASES.parent.mkdir(parents=True, exist_ok=True)
    RELEASES.write_text(json.dumps(known, indent=1), encoding="utf-8")


def known_releases():
    try:
        return json.loads(RELEASES.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def known_release(ident):
    found = known_releases().get(ident)
    return Release(*found) if found else None


def download(what, report):
    """Downloads a Release into `install/downloads` and checks its size and hash. Reuses it if already there."""
    target = DOWNLOADS / what.url.rsplit("/", 1)[-1]
    if target.is_file() and sha256(target) == what.sha256:
        return target
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    part, done, digest = target.with_name(target.name + ".part"), 0, hashlib.sha256()
    try:
        with open_url(what.url) as answer, open(part, "wb") as file:
            while block := answer.read(1 << 18):
                done += len(block)
                if done > what.size:
                    break
                digest.update(block)
                file.write(block)
                report(t("progress.downloading", name=target.name), done, what.size)
        if done != what.size or digest.hexdigest() != what.sha256:
            raise Problem("error.bad_download", file=target.name)
        os.replace(part, target)
    except OSError as error:
        raise Problem("error.download", said=str(error)) from None
    finally:
        part.unlink(missing_ok=True)
    return target


def write(target, data):
    """Writes a file whole or not at all."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fresh = target.with_name(target.name + ".new")
    fresh.write_bytes(data)
    os.replace(fresh, target)


def python(*arguments, timeout=600):
    """Runs a script in a separate process: with this same Python, isolated from the current folder, or with the .exe."""
    program = pathlib.Path(sys.executable)
    program = program.with_name("python.exe") if program.name.lower() == "pythonw.exe" else program
    order = [str(program), "--run-script" if paths.FROZEN else "-I"]
    return subprocess.run([*order, *map(str, arguments)], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW,
                          env=os.environ | {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
