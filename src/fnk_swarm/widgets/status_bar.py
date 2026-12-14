"""Footer de atalhos centralizado, com variantes por breakpoint (wide/medium/compact).

As descrições são chaves i18n (ex.: "footer.new_agent"), traduzidas em `relabel()`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.content import Content
from textual.widgets import Label, Static

from fnk_swarm.core.i18n import t
from fnk_swarm.widgets._tr import lang_of

# Um grupo é uma sequência de (tecla exibida, chave i18n); grupos são separados por " | ".
FooterSpec = Sequence[Sequence[tuple[str, str]]]

_NAMES = {"escape": "Esc", "pagedown": "PgDn", "pageup": "PgUp", "question_mark": "?", "tab": "Tab",
          "comma": ","}


def format_key(key: str) -> str:
    """'ctrl+n,alt+n' -> 'Ctrl+N'; teclas simples ('n', 'N', '?') ficam como estão."""
    first = key.split(",")[0].strip() if key != "," else ","
    if len(first) == 1 or first in _NAMES:
        return _NAMES.get(first, first)
    parts = [_NAMES.get(p, p.capitalize() if len(p) > 1 else p.upper()) for p in first.split("+")]
    return "+".join(parts)


def render_footer(groups: FooterSpec, lang: str = "en") -> Content:
    group_parts = []
    for group in groups:
        items = [
            Content.from_markup("[b $primary]$k[/] [$text-muted]$d[/]", k=key, d=t(desc, lang))
            for key, desc in group
        ]
        group_parts.append(Content.from_markup("[$text-muted] • [/]").join(items))
    return Content.from_markup("[$text-muted]  |  [/]").join(group_parts)


class StatusBar(Horizontal):
    def __init__(self, variants: Mapping[str, FooterSpec], **kwargs) -> None:
        super().__init__(**kwargs)
        self._variants = variants

    def compose(self) -> ComposeResult:
        yield Label("☰ ^B", id="sidebar-hint")
        for name in self._variants:
            yield Static(id=f"footer-{name}", classes="footer-variant")
        yield Label(id="update-hint")

    def on_mount(self) -> None:
        self.relabel()

    def relabel(self) -> None:
        lang = lang_of(self)
        for name, groups in self._variants.items():
            self.query_one(f"#footer-{name}", Static).update(render_footer(groups, lang))
        self.query_one("#update-hint", Label).update(f"↑ {t('footer.update', lang)}")

    def show_update(self) -> None:
        self.query_one("#update-hint", Label).add_class("-visible")

    def set_sidebar_hint(self, visible: bool, hidden_sessions: int) -> None:
        hint = self.query_one("#sidebar-hint", Label)
        hint.update(f"☰ ^B {hidden_sessions}" if hidden_sessions else "☰ ^B")
        hint.set_class(visible, "-visible")
