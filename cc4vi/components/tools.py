"""External programs the converter runs. Each is pinned to the version that was tested: newer ones are only announced."""
import zipfile

from cc4vi import paths, runners
from cc4vi.components import base
from cc4vi.localization import Problem

VISE_RAW = "https://raw.githubusercontent.com/letilav0/VISE/v1.2.1/"


class Tool(base.Component):
    """Files that come in one download. `files`: {name in the download: (path under tools, sha256)}.

    `installed_in`: where the user may already have them, inside the folder of the runner or of the game.
    """

    def __init__(self, ident, name, version, files, release=None, repository="", asset="", installed_in=""):
        self.id, self.name, self.version, self.installed_in = ident, name, version, installed_in
        self.files, self.release, self.repository, self.asset = files, release, repository, asset

    def copies(self):
        """The files the user already has that are the very same ones: ({name: file}, folders with other builds)."""
        found, others = {}, []
        if not self.installed_in:
            return found, others
        runner, game = runners.current(), runners.game_folder()
        roots = [*((runner.home, runner.folder) if runner else ()), *([game] if game else [])]
        for folder in dict.fromkeys(root / self.installed_in for root in roots):
            for name, (_, digest) in self.files.items():
                file = folder / name.rsplit("/", 1)[-1]
                try:
                    if name not in found and file.is_file():
                        if base.sha256(file) == digest:
                            found[name] = file
                        elif file.suffix == ".exe":
                            others.append(folder)
                except OSError:
                    pass
        return found, others

    def status(self):
        newest = base.known_release(self.id)
        latest = newest.version if newest else ""
        here = {path: paths.TOOLS / path for path, _ in self.files.values()}
        gone = [p for p, file in here.items() if not file.is_file()]
        if len(gone) == len(here):
            found, others = self.copies()
            if len(found) == len(self.files):
                folder = next(iter(found.values())).parent
                facts = (["tool.have_copy", {"folder": str(folder)}],)
            else:
                facts = tuple(["tool.other_copy", {"folder": str(folder)}] for folder in others[:1])
            return base.Status("missing", "", latest, facts, ("install",))
        wrong = gone + [p for p, digest in self.files.values() if p not in gone and base.sha256(here[p]) != digest]
        if wrong:
            return base.Status("damaged", self.version, latest, (["tool.wrong", {"files": ", ".join(wrong)}],), ("repair",))
        facts = [["tool.pinned", {"version": self.version}]] if base.older(self.version, latest) else []
        return base.Status("ready", self.version, latest, tuple(facts), ("repair",))

    def look(self):
        if self.repository:
            base.remember(self.id, base.release(self.repository, self.asset))

    def do(self, action, report):
        found, _ = self.copies()
        data = {}
        if len(found) == len(self.files):  # checked again below, like a download
            data = {name: file.read_bytes() for name, file in found.items()}
        elif self.release:
            package = base.download(self.release, report)
            with zipfile.ZipFile(package) as archive:
                data = {name: archive.read(name) for name in self.files}
        else:
            for done, name in enumerate(self.files, 1):
                with base.open_url(VISE_RAW + name) as answer:
                    data[name] = answer.read(1 << 22)
                report(name, done, len(self.files))
        for name, (_, digest) in self.files.items():
            if base.hashlib.sha256(data[name]).hexdigest() != digest:
                raise Problem("error.bad_download", file=name)
        for name, (path, _) in self.files.items():  # only once everything has been checked
            base.write(paths.TOOLS / path, data[name])
        return ["tool.done", {"name": self.name, "version": self.version}]


MODMEE = Tool(
    "modmee", "Modmee Garment Studio", "0.43.8",
    {"payload/editor/plugins/modmee_core/modmee_garment.exe":
     ("modmee-0.43.8/modmee_garment.exe", "5ca2fe3eec7fd3c58a92bab63896058caa9ebcb09b21711b7c427c9af4a915b7"),
     "payload/editor/plugins/modmee_core/additem-hosts.txt":
     ("modmee-0.43.8/additem-hosts.txt", "5c4fb378c32c10c70a557432be2c61e556891e0fee6eb414cc2b7df6880bc39d")},
    base.Release("0.43.8", "https://github.com/Modmee/modmee-character-editor/releases/download/v0.43.8/"
                 "ModmeeCharacterEditor-0.43.8-Universal.zip", 6543208,
                 "9653fe935576b6983a50a16c2d3bd29a132bf4c6e68c0f8c8b9a781cfc1a391f"),
    "Modmee/modmee-character-editor", r"ModmeeCharacterEditor-(\d+(?:\.\d+)+)-Universal\.zip",
    installed_in="plugins/modmee_core")
VICERPF = Tool(
    "vicerpf", "vicerpf", "0.17.0",
    {"vicerpf-v0.17.0-windows-x64/vicerpf.exe":
     ("vicerpf-0.17.0/vicerpf.exe", "42f54e4868bc3b082ef74049a76666bf10351d694392bfa146d48274c0853846"),
     "vicerpf-v0.17.0-windows-x64/LICENSE":
     ("vicerpf-0.17.0/LICENSE", "fe15bbb2017be99571f485bf0c811f8aab5ea858ab18d776c45d077245838cfb")},
    base.Release("0.17.0", "https://github.com/0x000NULL/vicerpf/releases/download/v0.17.0/"
                 "vicerpf-v0.17.0-windows-x64.zip", 13810546,
                 "b9a63fd4f5ed9dcfe80c008224ef0870a4a0a3f824d1c53812b3c2a0ebb37995"),
    "0x000NULL/vicerpf", r"vicerpf-v(\d+(?:\.\d+)+)-windows-x64\.zip")
_FILES = {
    "LICENSE": "7d03172fe49e3f60466badac47b3ddf015c3b3c5bca7afbdf55921f21c030c3d",
    "scripts/stream-prop/drawable_write.py": "a9aab484f44376f2a71d6178c50d71fec8d27d6c83826399bb1c4e64ed623363",
    "scripts/stream-prop/mesh.py": "dcb10f2a103371afaf4d8843e2b5a24cb4c468cae0d9d5e0c7d0aa00bf0df314",
    "scripts/stream-prop/rhash.py": "794dbbe88302ad779edd73cbaf3873dddcd08c4d9da881b540a32c8d64a131ec",
    "scripts/stream-prop/rsc8.py": "99c52543876ab1ec508fd1844559f8795f95c56f8a811cb3f97dd6ec46943340",
    "scripts/stream-prop/zdr.py": "73dd4e982b71d0c9f705cabbe84b23d5e638ca6482c4fa6f0d345eace27cb69a",
    "scripts/stream-texture/dgtex.py": "f9e0bbf3703982dfb9bf56051a0326ea1e18753cfd6d1e5833a553be06f33ce1",
    "scripts/stream-texture/stream_texture.py": "d69352997d874cd8b13157838c29727287c5dbe0ba152bda584db579517542e3",
    "scripts/stream-texture/ttpf.py": "604be0622eb945428b6b23d2c2d87887efe72836a2fe76cdcd456b520c5e3af0",
    "scripts/stream-texture/zdr_slots.py": "ff5bbaa0ec0f5ecbc9b9cf841a9fafde3535e05a12837e2990f3dad81a837224"}
SCRIPTS = Tool("vise_scripts", "@component.vise_scripts", "1.2.1",
               {name: (f"vise-scripts/{name}", digest) for name, digest in _FILES.items()})
