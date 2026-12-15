"""Aba Diff da sessão ativa (mock até a leitura real de `git diff` do workspace do agente)."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.content import Content
from textual.widgets import Static

from fnk_swarm.core.models import Role, Session
from fnk_swarm.widgets._tr import tr

MOCK_DIFF = """\
--- a/src/app.py
+++ b/src/app.py
@@ -12,7 +12,9 @@ def main() -> None:
     settings = load_settings()
-    run(settings)
+    # mock: as alterações reais dos agentes aparecem aqui
+    run(settings, agents=detect_agents())
+    report()
"""


def _line(markup: str, **vars: str) -> Content:
    return Content.from_markup(markup, **vars)


class DiffView(VerticalScroll):
    def compose(self) -> ComposeResult:
        yield Static()

    def show(self, session: Session | None) -> None:
        self.query_one(Static).update(Content("\n").join(self.lines(session)))

    def lines(self, session: Session | None) -> list[Content]:
        outputs = [m for m in session.messages if m.role is Role.AGENT and m.content] if session else []
        if not session or not outputs:
            name = session.label if session else "—"
            return [_line("[$text-muted]$t[/]", t=tr(self, "diff.empty", name=name))]
        out = []
        for raw in MOCK_DIFF.splitlines():
            if raw.startswith(("+++", "---")):
                out.append(_line("[b $white]$t[/]", t=raw))
            elif raw.startswith("@@"):
                out.append(_line("[$text-muted]$t[/]", t=raw))
            elif raw.startswith("+"):
                out.append(_line("[$primary]$t[/]", t=raw))
            elif raw.startswith("-"):
                out.append(_line("[$secondary]$t[/]", t=raw))
            else:
                out.append(_line("[$text-soft]$t[/]", t=raw))
        return out
