"""Visões Diff e Terminal da sessão ativa (mock até os agentes reais existirem)."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.content import Content
from textual.widgets import Static

from fnk_swarm.core.models import Role, Session, SessionKind

MOCK_DIFF = """\
--- a/src/fnk_swarm/core/providers/mock.py
+++ b/src/fnk_swarm/core/providers/mock.py
@@ -12,7 +12,9 @@ class MockProvider:
     def __init__(self, delay: float = 0.03) -> None:
-        self.delay = delay
+        self.delay = max(0.0, delay)
+        # mock: alterações reais dos agentes aparecem aqui
+        self.ready = True
"""


def _line(markup: str, **vars: str) -> Content:
    return Content.from_markup(markup, **vars)


class SessionView(VerticalScroll):
    """Base: um Static rolável redesenhado para a sessão ativa."""

    def compose(self) -> ComposeResult:
        yield Static()

    def show(self, session: Session | None) -> None:
        self.query_one(Static).update(Content("\n").join(self.lines(session)))

    def lines(self, session: Session | None) -> list[Content]:  # pragma: no cover
        raise NotImplementedError


class DiffView(SessionView):
    def lines(self, session: Session | None) -> list[Content]:
        replies = [m for m in session.messages if m.role is Role.ASSISTANT] if session else []
        if not session or session.kind is not SessionKind.AGENT or not replies:
            name = session.title if session else "this session"
            return [_line("[$text-muted]No code changes from $name yet.[/]", name=name)]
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


class TerminalView(SessionView):
    def lines(self, session: Session | None) -> list[Content]:
        if not session or session.kind is not SessionKind.AGENT:
            return [
                _line("[$text-muted]The terminal is attached to agents only.[/]"),
                _line("[$text-muted]Press [b $primary]a[/] to spin one up.[/]"),
            ]
        out = [_line("[$text-muted]$ fnk-agent attach $name  # mock[/]", name=session.title)]
        for msg in session.messages:
            if msg.role is Role.USER:
                out.append(_line("[b $primary]❯[/] [$white]$t[/]", t=msg.content))
            elif msg.role is Role.ASSISTANT and msg.content:
                first = msg.content.strip().splitlines()[0][:120]
                out.append(_line("[$text-muted]  $t[/]", t=first))
                out.append(_line("[$white]  ✓ done[/]"))
        if len(out) == 1:
            out.append(_line("[$white]$name ready.[/] [$text-muted]Send a task from Preview / Chat.[/]", name=session.title))
        return out
