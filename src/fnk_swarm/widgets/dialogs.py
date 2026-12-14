"""Diálogos modais: ajuda de atalhos (?) e novo agente com prompt (N), traduzidos."""

from __future__ import annotations

from collections.abc import Iterable

from rich.cells import cell_len
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.content import Content
from textual.screen import ModalScreen
from textual.widgets import Input, Label, Static

from fnk_swarm.widgets._tr import tr
from fnk_swarm.widgets.status_bar import format_key

KEY_COLUMN = 10


class HelpScreen(ModalScreen[None]):
    BINDINGS = [
        Binding("escape,q,question_mark,enter", "dismiss", "Close", show=False),
    ]

    def __init__(self, bindings: Iterable[Binding]) -> None:
        super().__init__()
        # A descrição da Binding é a chave i18n (ex.: "help.new_agent").
        self._shortcuts = [b for b in bindings if b.description]

    def compose(self) -> ComposeResult:
        rows = []
        for b in self._shortcuts:
            key = format_key(b.key_display or b.key)
            rows.append(Content.from_markup(
                "[b $primary]$key[/]  [$text-soft]$desc[/]",
                key=key + " " * max(0, KEY_COLUMN - cell_len(key)),
                desc=tr(self, b.description),
            ))
        with Vertical(classes="dialog"):
            yield Label(tr(self, "help.title"), classes="dialog-title")
            yield Static(Content("\n").join(rows))
            yield Label(tr(self, "help.close"), classes="dialog-hint")


class PromptScreen(ModalScreen[str | None]):
    BINDINGS = [Binding("escape", "cancel", "Cancel", show=False)]

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label(tr(self, "prompt.title"), classes="dialog-title")
            yield Input(placeholder=tr(self, "prompt.placeholder"), id="initial-prompt")
            yield Label(tr(self, "prompt.hint"), classes="dialog-hint")

    def on_mount(self) -> None:
        self.query_one(Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.dismiss(event.value.strip() or None)

    def action_cancel(self) -> None:
        self.dismiss(None)
