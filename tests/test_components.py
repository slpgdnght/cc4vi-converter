"""Installing VISE and the tools, with a made-up runner and bundle: nothing is downloaded."""
import hashlib
import json
import os
import pathlib
import sys
import tempfile
import time
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cc4vi import paths, runners, settings  # noqa: E402
from cc4vi.components import base, tools, vise  # noqa: E402
from cc4vi.runners import base as runner_base  # noqa: E402

# It behaves like VISE's manager: copies what is under payload/, keeps vise.ini and says what it did.
MANAGER = '''
import argparse, json, pathlib, sys, zipfile
p = argparse.ArgumentParser(); p.add_argument("order"); p.add_argument("--target"); p.add_argument("--bundle")
p.add_argument("--platform"); p.add_argument("--json", action="store_true"); p.add_argument("--dry-run", action="store_true")
p.add_argument("--keep-kerosene-hotkeys", action="store_true"); a = p.parse_args()
home, actions, wrong = pathlib.Path(a.target), [], (pathlib.Path(a.target) / "make-it-fail").is_file()
with zipfile.ZipFile(a.bundle) as z:
    for name in z.namelist():
        rel = name.split("/", 1)[1]
        if rel.startswith("tools/") or rel == "SHA256SUMS.txt": continue
        file, data = home / rel, z.read(name)
        act = "keep" if rel == "vise.ini" and file.exists() else "unchanged" if file.is_file() and file.read_bytes() == data else "update" if file.exists() else "create"
        actions.append({"action": act, "path": rel, "detail": ""})
        if act in ("update", "create") and not a.dry_run:
            file.parent.mkdir(parents=True, exist_ok=True); file.write_bytes(data)
            if wrong: sys.exit("half done")
print(json.dumps({"schema": "vise.install.v1", "target": str(home), "dry_run": a.dry_run, "actions": actions}))
'''


class ComponentsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name).resolve()
        self.home = self.folder / "runner"
        self.home.mkdir()
        (self.home / "my-runner.exe").write_bytes(b"MZ")
        (self.home / "vise.ini").write_text("mine")
        for owner, name, value in ((vise, "BACKUPS", self.folder / "backups"), (base, "RELEASES", self.folder / "r.json"),
                                   (base, "DOWNLOADS", self.folder / "downloads"), (paths, "TOOLS", self.folder / "tools"),
                                   (paths, "SETTINGS", self.folder / "settings.json")):
            self.patch(owner, name, value)
        self.processes = self.patch(runner_base, "processes", mock.Mock(return_value=[]))
        runners.choose("other", self.home)
        self.part = vise.Vise()

    def patch(self, owner, name, value):
        patch = mock.patch.object(owner, name, value)
        self.addCleanup(patch.stop)
        return patch.start()

    def publish(self, version, features=("packages",)):
        """A bundle as if it had been published, already downloaded."""
        files = {n: f"{n} {version}".encode() for n in vise.needed_files()}
        files |= {"vise.ini": b"default", "vise-bundle.json": json.dumps({"version": version, "features": list(features)}).encode(),
                  "tools/vise-manage.py": MANAGER.encode()}
        files["SHA256SUMS.txt"] = "".join(f"{hashlib.sha256(d).hexdigest()}  {n}\n" for n, d in files.items()).encode()
        package = self.folder / f"downloads/VISE-Runner-Bundle-{version}-windows-x64.zip"
        package.parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(package, "w") as archive:
            for name, data in files.items():
                archive.writestr(f"VISE-{version}/{name}", data)
        found = base.Release(version, f"https://example.invalid/{package.name}", package.stat().st_size, base.sha256(package))
        self.patch(base, "release", mock.Mock(return_value=found))

    def do(self, action):
        return self.part.do(action, lambda *_: None)

    def state(self):
        return self.part.status().state

    def test_install_update_and_undo(self):
        self.assertEqual(self.state(), "missing")
        self.publish("1.2.1")
        self.do("install")
        self.assertEqual((self.state(), (self.home / "vise.ini").read_text()), ("ready", "mine"))
        self.publish("1.3.0")
        self.part.look()
        self.assertEqual((self.state(), self.part.status().latest), ("outdated", "1.3.0"))
        self.do("update")
        self.assertEqual((self.state(), self.part.status().version), ("ready", "1.3.0"))
        (self.home / "vise.ini").write_text("changed later")
        self.assertEqual(self.do("restore"), ["vise.restored_left", {"files": "vise.ini"}])
        self.assertEqual(self.part.status().version, "1.2.1")
        self.do("restore")
        self.assertEqual(self.state(), "missing")
        self.assertEqual(sorted(p.name for p in self.home.rglob("*") if p.is_file()), ["my-runner.exe", "vise.ini"])
        with self.assertRaises(ValueError):
            self.do("restore")

    def test_working_only_when_the_log_says_so(self):
        self.publish("1.2.1")
        self.do("install")
        lines = ["vise_core bootstrap started; version=1.2.1; root=x", "matched target image: build='1.0.2.1'",
                 *(f"loaded plugin '{p}'" for p in vise.PLUGINS)]
        log = self.home / "vise.log"
        log.write_text("\n".join(lines[:-1]))
        self.assertEqual(self.state(), "ready")  # one part did not load
        log.write_text("\n".join(lines))
        self.assertEqual(self.state(), "working")
        os.utime(log, (time.time() - 9999,) * 2)  # from before the installation
        self.assertEqual(self.state(), "ready")

    def test_failure_leaves_the_runner_as_it_was(self):
        (self.home / "make-it-fail").write_text("")
        before = {p: p.read_bytes() for p in self.home.rglob("*") if p.is_file()}
        self.publish("1.2.1")
        with self.assertRaisesRegex(ValueError, "put back as it was"):
            self.do("install")
        self.assertEqual({p: p.read_bytes() for p in self.home.rglob("*") if p.is_file()}, before)

    def test_refuses_when_it_should(self):
        self.publish("1.2.1")
        self.processes.return_value = ['"my-runner.exe","1"']
        with self.assertRaisesRegex(ValueError, "Close the game"):
            self.do("install")
        self.processes.return_value = []
        self.do("install")
        self.publish("1.1.0")
        with self.assertRaisesRegex(ValueError, "newer than the published"):
            self.do("update")
        vise.check_ready(runners.current())
        (self.home / "plugins/vise-textures.asi").rename(self.home / "plugins/vise-textures.asi.off")
        self.assertEqual(self.state(), "disabled")
        with self.assertRaisesRegex(ValueError, "not ready"):
            vise.check_ready(runners.current())
        self.do("enable")
        self.assertEqual(self.state(), "ready")
        (self.home / "vise_core.dll").write_bytes(b"other")
        self.assertEqual(self.state(), "damaged")
        self.assertIsNone(vise.inside(self.home, "../out.txt"))
        self.assertIsNone(vise.inside(self.home, "C:/out.txt"))

    def test_tools_are_checked_before_they_are_kept(self):
        good = {"a.txt": ("tool/a.txt", hashlib.sha256(b"a").hexdigest()), "b.txt": ("tool/b.txt", hashlib.sha256(b"b").hexdigest())}
        package = self.folder / "downloads/tool.zip"
        package.parent.mkdir()
        with zipfile.ZipFile(package, "w") as archive:
            archive.writestr("a.txt", "a")
            archive.writestr("b.txt", "b")
        found = base.Release("1.0", "https://example.invalid/tool.zip", package.stat().st_size, base.sha256(package))
        tool = tools.Tool("tool", "Tool", "1.0", good, found)
        self.assertEqual(tool.status().state, "missing")
        tool.do("install", lambda *_: None)
        self.assertEqual(tool.status().state, "ready")
        (paths.TOOLS / "tool/b.txt").write_text("changed")
        self.assertEqual(tool.status().state, "damaged")
        wrong = tools.Tool("tool", "Tool", "1.0", good | {"b.txt": ("tool/b.txt", "0" * 64)}, found)
        (paths.TOOLS / "tool/a.txt").unlink()
        with self.assertRaises(ValueError):
            wrong.do("repair", lambda *_: None)
        self.assertFalse((paths.TOOLS / "tool/a.txt").exists())  # nothing is written if one is wrong

    def test_download_is_verified(self):
        class Answer:
            def __init__(self):
                self.blocks = [b"bad", b""]

            def read(self, _):
                return self.blocks.pop(0)

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass
        self.patch(base, "open_url", lambda url: Answer())
        with self.assertRaisesRegex(ValueError, "not the official file"):
            base.download(base.Release("1", "https://example.invalid/x.zip", 3, "0" * 64), lambda *_: None)
        self.assertEqual(list((self.folder / "downloads").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
