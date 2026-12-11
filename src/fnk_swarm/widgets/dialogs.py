"""Diálogos modais: ajuda de atalhos e novo chat com prompt inicial."""

from __future__ import annotations

from collections.abc import Iterable

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.content import Content
from textual.screen import ModalScreen
from textual.widgets import Input, Label, Static

from fnk_swarm.widgets.status_bar import format_key


class HelpScreen(ModalScreen[None]):
    BINDINGS = [
        Binding("escape,q,question_mark,enter", "dismiss", "Close", show=False),
    ]

    def __init__(self, bindings: Iterable[Binding]) -> None:
        super().__init__()
        self._shortcuts = [b for b in bindings if b.description]

    def compose(self) -> ComposeResult:
        rows = [
            Content.from_markup(
                "[b $primary]$key[/]  [$text-soft]$desc[/]",
                key=format_key(b.key_display or b.key).ljust(10),
                desc=b.description,
            )
            for b in self._shortcuts
        ]
        with Vertical(classes="dialog"):
            yield Label("KEYBOARD SHORTCUTS", classes="dialog-title")
            yield Static(Content("\n").join(rows))
            yield Label("Esc or ? to close", classes="dialog-hint")


class PromptScreen(ModalScreen[str | None]):
    BINDINGS = [Binding("escape", "cancel", "Cancel", show=False)]

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label("NEW CHAT WITH PROMPT", classes="dialog-title")
            yield Input(placeholder="What should the AI do?", id="initial-prompt")
            yield Label("Enter start · Esc cancel", classes="dialog-hint")

    def on_mount(self) -> None:
        self.query_one(Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.dismiss(event.value.strip() or None)

    def action_cancel(self) -> None:
        self.dismiss(None)
