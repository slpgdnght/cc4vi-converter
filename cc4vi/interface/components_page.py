"""Components: what the clothes need to work, its state, and the buttons that install, update or repair it."""
from PySide6.QtWidgets import QVBoxLayout, QWidget

from cc4vi import components, localization, runners
from cc4vi.interface.widgets import button, card, clear, column, label, page, row, scroll
from cc4vi.localization import said, t

TONES = {"working": "good", "ready": "good", "outdated": "warn", "disabled": "warn"}


class ComponentsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        look, fix = window.heavy(button(t("components.look"), self.look),
                                 button(t("components.fix_all"), self.fix_all, True, tip=t("components.fix_all_tip")))
        own, layout = page(t("nav.components"), t("components.about"), look, fix)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(own)
        self.cards, self.found, self.own = column(gap=12), [], []
        layout.addWidget(scroll(self.cards), 1)

    def opened(self):
        self.refresh(True)

    def refresh(self, now=False):
        if now or self.isVisible():
            self.window_.run(t("progress.checking"), lambda _: [(c, c.status()) for c in components.ALL], self.show_all, look=True)

    def show_all(self, found):
        self.found = found
        for widget in self.own:  # the buttons of the old cards are about to go
            if widget in self.window_.blocking:
                self.window_.blocking.remove(widget)
        self.own = []
        layout = self.cards.layout()
        clear(layout)
        for component, status in found:
            layout.addWidget(self.build(component, status))
        layout.addStretch()

    def build(self, component, status):
        badge = label(t(f"component_state.{status.state}"), "badge", tone=TONES.get(status.state, "bad"))
        head = [label(said(component.name), "title"), badge, None]
        for number, action in enumerate(status.actions):
            main = number == 0 and action not in ("repair", "prepare", "restore") or status.state in ("missing", "damaged") and not number
            head.append(button(t(f"action.{action}"), lambda c=component, a=action: self.do(c, a), main))
            self.own.append(self.window_.heavy(head[-1]))
        parts = [row(*head), label(t(f"component.{component.id}_about"), "soft", True)]
        versions = [t("components.version", version=status.version)] if status.version else []
        versions += [t("components.latest", version=status.latest)] if status.latest else []
        if versions:
            parts.append(label(" · ".join(versions)))
        if status.facts:
            parts.append(label("\n".join(t(key, **values) for key, values in status.facts), "soft", True))
        return card(*parts)

    def look(self):
        def work(report):
            wrong = []
            for number, component in enumerate(components.ALL, 1):
                report(t("progress.looking", name=said(component.name)), number, len(components.ALL))
                try:
                    component.look()
                except ValueError as error:
                    wrong.append(f"{said(component.name)}: {error}")
            return wrong

        def done(wrong):
            self.refresh(True)
            if wrong:
                self.window_.warn(t("components.look"), "\n".join(wrong))

        self.window_.run(t("components.look"), work, done, True)

    def confirm(self, component, action):
        if component.id == "vise":
            runner = runners.current()
            text = t(f"confirm.vise_{'install' if action in ('install', 'update', 'repair') else action}",
                     runner=said(runner.adapter.name), folder=str(runner.home))
            if not runner.adapter.verified:
                text += "\n\n" + t("confirm.unverified")
        else:
            text = t("confirm.game_files" if component.id == "game_files" else "confirm.tool", name=said(component.name))
        return self.window_.ask(said(component.name), text, t(f"action.{action}"))

    def do(self, component, action):
        if not self.confirm(component, action):
            return

        def done(result):
            self.window_.changed()
            self.window_.show_runner()
            self.refresh(True)
            self.window_.tell(said(component.name), t(result[0], **result[1]))

        self.window_.run(said(component.name), lambda report: component.do(action, report), done, True)

    def fix_all(self):
        """Installs or repairs what is not right. What already is stays as it is."""
        wanted = [(c, s.actions[0]) for c, s in self.found
                  if s.state not in ("working", "ready", "blocked") and s.actions and s.actions[0] != "restore"]
        waiting = [c for c, s in self.found if s.state == "blocked" and c.id == "game_files" and runners.game_folder()]
        if not wanted:
            self.window_.tell(t("components.fix_all"), t("components.all_right"))
            return
        names = "\n".join(f"• {said(c.name)}: {t('action.' + a)}" for c, a in wanted)
        runner = runners.current()
        text = t("components.fix_all_text") + "\n\n" + names
        if runner and any(c.id == "vise" for c, _ in wanted):
            text += "\n\n" + t("confirm.vise_install", runner=said(runner.adapter.name), folder=str(runner.home))
            if not runner.adapter.verified:
                text += "\n\n" + t("confirm.unverified")
        if not self.window_.ask(t("components.fix_all"), text, t("components.fix_all")):
            return

        def work(report):
            out = []
            for component, action in (*wanted, *((c, "prepare") for c in waiting)):
                try:
                    said_ = component.do(action, report)
                    out.append((True, f"{said(component.name)}: {localization.t(said_[0], **said_[1])}"))
                except (ValueError, OSError) as error:  # one that fails does not stop the others
                    out.append((False, f"{said(component.name)}: {error}"))
            return out

        def done(results):
            self.window_.changed()
            self.refresh(True)
            tell = self.window_.tell if all(good for good, _ in results) else self.window_.warn
            tell(t("components.fix_all"), "\n\n".join(text for _, text in results))

        self.window_.run(t("components.fix_all"), work, done, True)
