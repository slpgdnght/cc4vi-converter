"""In game: what will reach the game, whether everything is ready, and the buttons to install and remove it."""
from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from cc4vi import components, runners
from cc4vi.components import vise
from cc4vi.converter import catalog, engine, mod_install
from cc4vi.interface.widgets import button, card, clear, column, label, page, row, scroll
from cc4vi.localization import said, t

SIGNS = {"good": "✓", "warn": "!", "bad": "✕"}


class GamePage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_, self.library = window, window.library
        install, remove = window.heavy(button(t("game.install"), self.install, True, "game"),
                                       button(t("game.remove"), self.remove))
        own, layout = page(t("nav.game"), t("game.about"), remove, install)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(own)
        self.checks, self.now = column(gap=9), column(gap=6)
        self.list = QListWidget(iconSize=QSize(56, 56))
        self.total = label("", "soft", True)
        left = scroll(column(card(label(t("game.now"), "title"), self.now), card(label(t("game.checks"), "title"), self.checks),
                             card(label(t("game.how"), "title"), label(t("game.steps"), "soft", True)), None, gap=12))
        right = column(label(t("game.chosen"), "title"), self.total, self.list, kind="column", margin=14)
        line = row(left, right, gap=12)
        line.setStretch(0, 3)
        line.setStretch(1, 2)
        layout.addLayout(line, 1)

    def opened(self):
        self.refresh(True)

    def refresh(self, now=False):
        if not (now or self.isVisible()):
            return  # it is brought up to date when it is opened
        chosen, playable = engine.chosen(self.library), engine.playable(self.library)
        with catalog.connect(self.library) as base:
            rows = {r["id"]: r for r in catalog.garments_of(base)}
        self.list.clear()
        for choice in playable:
            garment = rows.get(choice["garment"])
            if garment:
                picture = self.library / "garments" / garment["id"] / f"{choice['variant']:02d}.jpg"
                self.list.addItem(QListWidgetItem(QIcon(str(picture)), f"{garment['name']}\n{choice['who'].title()} · "
                                                  f"{t('game.colour', number=choice['variant'])}"))
        left = len(chosen) - len(playable)
        self.total.setText(t("count.colours", count=len(playable))
                           + (" · " + t("game.left_out", count=left) if left else ""))
        self.window_.run(t("progress.checking"), lambda _: self.look(len(playable)), self.show_checks,
                         look=True)

    @staticmethod
    def look(chosen):
        """Everything that has to be right, as (tone, text, page that fixes it)."""
        out, runner, state = [], runners.current(), None
        if not runner or not runner.programs:
            out.append(("bad", t("check.no_runner"), "settings"))
        else:
            name = said(runner.adapter.name)
            out.append(("good", t("check.runner", runner=name), "") if runner.adapter.verified
                       else ("warn", t("check.runner_unverified", runner=name), "settings"))
            out += [("warn", t(note), "settings") for note in runner.adapter.notes(runner.folder)]
            found = vise.COMPONENT.status_in(runner)
            tone = {"working": "good", "ready": "good", "outdated": "warn"}.get(found.state, "bad")
            out.append((tone, f"VISE {found.version}: {t('component_state.' + found.state)}",
                        "" if tone == "good" else "components"))
            saves = runner.saves()
            out.append(("good", t("check.saves", count=len(saves)), "") if saves else ("warn", t("check.no_saves"), ""))
            state = mod_install.status(runner)
        game = runners.game_folder()
        good = bool(game) and runners.is_game(game)
        out.append(("good", t("check.game"), "") if good else ("bad", t("error.no_game"), "settings"))
        wrong = [said(c.name) for c in components.ALL if c.id != "vise" and c.status().state != "ready"]
        out.append(("bad", t("check.tools_wrong", names=", ".join(wrong)), "components") if wrong
                   else ("good", t("check.tools"), ""))
        out.append(("good", t("check.chosen", count=chosen), "") if chosen else ("bad", t("check.none_chosen"), "library"))
        return out, state

    def show_checks(self, found):
        checks, state = found
        clear(self.checks.layout())
        for tone, text, where in checks:
            line = [label(SIGNS[tone], tone=tone), label(text, wrap=True)]
            if where:
                line.append(button(t("button.fix"), lambda w=where: self.window_.go(w)))
            box = row(*line)
            box.setStretch(1, 1)
            self.checks.layout().addLayout(box)
        clear(self.now.layout())
        if not state or not state["installed"]:
            lines = [("", t("game.nothing"))]
        else:
            lines = [("", t("game.installed", count=state["garments"], date=state["date"] or "?")),
                     ("good" if state["seen"] else "warn", t("game.seen" if state["seen"] else "game.not_seen"))]
            if not state["intact"]:
                lines.append(("bad", t("game.not_intact")))
        for tone, text in lines:
            self.now.layout().addWidget(label(text, wrap=True, tone=tone))

    def install(self):
        chosen, every = engine.playable(self.library), len(engine.chosen(self.library))
        if not chosen:
            self.window_.tell(t("game.install"), t("game.all_off" if every else "check.none_chosen"))
            return
        runner = runners.current()
        if not runner:
            self.window_.go("settings")
            return
        name = said(runner.adapter.name)
        text = t("game.install_text", count=len(chosen), runner=name)
        if every > len(chosen):
            text += "\n\n" + t("game.install_left", count=every - len(chosen))
        if not runner.adapter.verified:
            text += "\n\n" + t("game.install_unverified", runner=name)
        if not runner.saves():
            text += "\n\n" + t("check.no_saves")
        if self.window_.ask(t("game.install"), text, t("game.install")):
            self.window_.run(t("progress.building"), lambda report: engine.export(self.library, report), self.installed, True)

    def installed(self, result):
        self.window_.changed()
        count, copies = result
        self.window_.tell(t("game.install"), t("game.install_done", count=count) + "\n\n"
                          + (t("game.saves_at", folder=str(copies)) if copies else t("check.no_saves")))

    def remove(self):
        if self.window_.ask(t("game.remove"), t("game.remove_text"), t("game.remove")):
            self.window_.run(t("progress.removing"), lambda _: engine.remove(self.library), self.removed, True)

    def removed(self, result):
        self.window_.changed()
        self.window_.tell(t("game.remove"), t("game.removed" if result[0] else "game.nothing"))
