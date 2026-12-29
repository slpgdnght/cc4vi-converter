"""The Python libraries of requirements.txt. The .exe brings them inside; from the source code they are in `.venv`."""
import importlib.metadata
import pathlib
import re

from cc4vi import paths
from cc4vi.components import base
from cc4vi.localization import Problem, t

REQUIREMENTS = pathlib.Path(__file__).resolve().parents[2] / "requirements.txt"  # the .exe carries a copy


class PythonPackages(base.Component):
    id, name = "python", "@component.python"

    def status(self):
        wrong, right = [], []
        for name, wanted in re.findall(r"^([\w-]+)==([\w.]+)", REQUIREMENTS.read_text("utf-8"), re.M):
            try:
                found = importlib.metadata.version(name)
            except importlib.metadata.PackageNotFoundError:
                found = "–"
            (right if found == wanted else wrong).append(f"{name} {found}" + ("" if found == wanted else f" → {wanted}"))
        if wrong:
            return base.Status("outdated", facts=(["python.wrong", {"packages": ", ".join(wrong)}],), 
                               actions=() if paths.FROZEN else ("update",))
        return base.Status("ready", facts=(["python.right", {"packages": ", ".join(right)}],))

    def do(self, action, report):
        report(t("progress.python"), 0, 0)
        done = base.python("-m", "pip", "install", "--only-binary", ":all:", "-r", REQUIREMENTS)
        if done.returncode:
            raise Problem("error.pip", said=(done.stderr or done.stdout).strip()[-300:])
        return ["python.done", {}]


COMPONENT = PythonPackages()
