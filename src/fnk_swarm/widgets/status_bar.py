"""Footer de atalhos centralizado, com variantes por breakpoint (wide/medium/compact)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.content import Content
from textual.widgets import Label, Static

# Um grupo é uma sequência de (tecla exibida, descrição); grupos são separados por " | ".
FooterSpec = Sequence[Sequence[tuple[str, str]]]

_NAMES = {"escape": "Esc", "pagedown": "PgDn", "pageup": "PgUp", "question_mark": "?", "tab": "Tab"}


def format_key(key: str) -> str:
    """'ctrl+n,alt+n' -> 'Ctrl+N'; teclas simples ('n', 'N', '?') ficam como estão."""
    first = key.split(",")[0].strip()
    if len(first) == 1:
        return first
    parts = [_NAMES.get(p, p.capitalize() if len(p) > 1 else p.upper()) for p in first.split("+")]
    return "+".join(parts)


def render_footer(groups: FooterSpec) -> Content:
    group_parts = []
    for group in groups:
        items = [
            Content.from_markup("[b $primary]$k[/] [$text-muted]$d[/]", k=key, d=desc) for key, desc in group
        ]
        group_parts.append(Content.from_markup("[$text-muted] • [/]").join(items))
    return Content.from_markup("[$text-muted]  |  [/]").join(group_parts)


class StatusBar(Horizontal):
    def __init__(self, variants: Mapping[str, FooterSpec], **kwargs) -> None:
        super().__init__(**kwargs)
        self._variants = variants

    def compose(self) -> ComposeResult:
        yield Label("☰ ^B", id="sidebar-hint")
        for name, groups in self._variants.items():
            yield Static(render_footer(groups), id=f"footer-{name}", classes="footer-variant")

    def set_sidebar_hint(self, visible: bool, hidden_sessions: int) -> None:
        hint = self.query_one("#sidebar-hint", Label)
        hint.update(f"☰ ^B {hidden_sessions}" if hidden_sessions else "☰ ^B")
        hint.set_class(visible, "-visible")
