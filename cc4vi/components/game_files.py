"""The few files of the user's own game needed to fit clothes on the real bodies. The game is only read."""
import subprocess

from cc4vi import paths, runners
from cc4vi.components import base
from cc4vi.converter import bodies, fitting
from cc4vi.localization import Problem, t

STORE = fitting.PLUGINS / "modmee_garments/reference"


class GameFiles(base.Component):
    id, name = "game_files", "@component.game_files"

    def status(self):
        game = runners.game_folder()
        ready = bool(game) and runners.is_game(game) and paths.VICERPF.is_file() and paths.MODMEE.is_file()
        why = () if ready else (["game_files.needs", {}],)
        listing = STORE / "reference.txt"
        if not listing.is_file():
            return base.Status("missing" if ready else "blocked", facts=why, actions=("prepare",) if ready else ())
        rows = [line.rsplit(" ", 2) for line in listing.read_text("utf-8").splitlines()[1:] if line.count(" ") >= 2]
        wrong = [name for name, _, digest in rows if not (STORE / f"{name}.zdd").is_file()
                 or base.sha256(STORE / f"{name}.zdd") != digest]
        wrong += [who for who in bodies.PARTS if not (bodies.BODIES / f"{who}.npz").is_file()]
        if wrong or not rows:
            return base.Status("damaged", facts=(["tool.wrong", {"files": ", ".join(wrong)}], *why),
                               actions=("prepare",) if ready else ())
        return base.Status("ready", facts=(["game_files.right", {"count": len(rows)}],), actions=("prepare",) if ready else ())

    def do(self, action, report):
        game = runners.game_folder()
        if not game or not runners.is_game(game):
            raise Problem("error.no_game")
        fitting.check_tool()
        fitting.PLUGINS.mkdir(parents=True, exist_ok=True)
        report(t("progress.reference"), 1, 2)
        done = subprocess.run([str(paths.MODMEE), "reference", "--plugins", str(fitting.PLUGINS), "--vicerpf",
                               str(paths.VICERPF), "--game", str(game)], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=600, creationflags=subprocess.CREATE_NO_WINDOW)
        last = (done.stdout.strip().splitlines() or [""])[-1]
        if done.returncode or not last.startswith("OK"):
            raise Problem("error.modmee", command="reference", said=last or done.stderr.strip()[-300:])
        report(t("progress.bodies"), 2, 2)
        bodies.extract(game)
        bodies.load.cache_clear()
        return ["game_files.done", {}]


COMPONENT = GameFiles()
