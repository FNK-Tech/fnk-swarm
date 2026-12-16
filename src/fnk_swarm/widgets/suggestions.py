"""Menu de sugestões do campo de tarefa: `/` (comandos e skills) e `@` (arquivos da pasta).

`Suggestions` liga o núcleo (`core/slash.py`, `core/mentions.py`) a um `PromptArea`: abre quando há
um gatilho sob o cursor, filtra a cada tecla e usa `PromptArea.key_hook` para setas, Tab, Enter e Esc.
A leitura do disco roda numa thread ao abrir; até ela terminar, valem os comandos da TUI e o que
foi lido da última vez.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from rich.cells import cell_len
from rich.text import Text
from textual import events
from textual.widget import Widget

from fnk_swarm.core.mentions import Trigger, active_trigger, filter_files, list_files, mention_text
from fnk_swarm.core.slash import LOCAL_COMMANDS, SlashEntry, discover, filter_entries
from fnk_swarm.styles.theme import TOKENS
from fnk_swarm.widgets._tr import accent_of, tr
from fnk_swarm.widgets.prompt_area import PromptArea

MAX_ROWS = 8
LIMIT = 50


@dataclass(frozen=True)
class Suggestion:
    label: str
    insert: str
    detail: str = ""


class Suggestions(Widget):
    """Fica logo acima do campo; `source` devolve (agente, pasta) atuais da sessão."""

    def __init__(self, area: PromptArea, source: Callable[[], tuple[str, Path]]) -> None:
        super().__init__(id="suggestions")
        self.display = False
        self.area = area
        self.source = source
        self.items: list[Suggestion] = []
        self.index = 0
        self._trigger: Trigger | None = None
        self._dismissed: tuple[str, int] | None = None  # gatilho fechado com Esc
        self._opened: tuple[str, int] | None = None  # gatilho cuja leitura do disco já foi pedida
        self._commands: tuple[SlashEntry, ...] = LOCAL_COMMANDS
        self._files: tuple[str, ...] = ()
        area.key_hook = self._on_area_key

    @property
    def is_open(self) -> bool:
        return self.display

    # ---------- abrir, filtrar, fechar ----------

    def sync(self) -> None:
        """Recalcula o menu pelo texto, cursor e foco atuais do campo."""
        area = self.area
        trigger = active_trigger(area.text, area.cursor_index) if area.has_focus else None
        if trigger is None or not area.selection.is_empty:
            if area.has_focus:  # perder o foco não desfaz um Esc
                self._dismissed = None
            self._opened = None
            self._close()
            return
        key = (trigger.kind, trigger.start)
        if key == self._dismissed:
            self._close()
            return
        if key != self._opened:
            self._opened = key
            self.run_worker(self._load(trigger.kind), group="suggestions", exclusive=True)
        if trigger != self._trigger:
            self.index = 0
        self._trigger = trigger
        self._fill()

    async def _load(self, kind: str) -> None:
        agent, cwd = self.source()
        if kind == "/":
            self._commands = await asyncio.to_thread(discover, agent, cwd)
        else:
            self._files = await asyncio.to_thread(list_files, cwd)
        if self._trigger is not None:
            self._fill()

    def _fill(self) -> None:
        assert self._trigger is not None
        query = self._trigger.query
        if self._trigger.kind == "/":
            self.items = [
                Suggestion(f"/{e.name}", f"/{e.name}",
                           tr(self, e.description_key) if e.description_key else e.description)
                for e in filter_entries(self._commands, query, limit=LIMIT)
            ]
        else:
            self.items = [Suggestion(path, mention_text(path))
                          for path in filter_files(self._files, query, LIMIT)]
        if not self.items:
            self.display = False
            return
        self.index = min(self.index, len(self.items) - 1)
        self.styles.height = self.rows
        self.display = True
        self.refresh()

    def _close(self) -> None:
        self._trigger = None
        self.display = False

    # ---------- teclado e mouse ----------

    def _on_area_key(self, key: str) -> bool:
        """True = a tecla era do menu. Enter com o item já escrito por inteiro envia a tarefa."""
        if not self.is_open or self._trigger is None:
            return False
        if key in ("up", "down"):
            self.index = (self.index + (1 if key == "down" else -1)) % len(self.items)
            self.refresh()
        elif key == "escape":
            self._dismissed = (self._trigger.kind, self._trigger.start)
            self._close()
        elif key == "enter" and self._typed_in_full():
            self._close()
            return False
        else:
            self.accept()
        return True

    def _typed_in_full(self) -> bool:
        assert self._trigger is not None
        typed = self.area.text[self._trigger.start:self._trigger.end]
        return typed == self.items[self.index].insert

    def accept(self) -> None:
        """Troca o trecho digitado pelo item escolhido, seguido de um espaço."""
        trigger = self._trigger
        if trigger is None:
            return
        end = trigger.end
        if self.area.text[end:end + 1] == " ":
            end += 1
        self._close()
        self.area.replace_span(trigger.start, end, self.items[self.index].insert + " ")

    def on_click(self, event: events.Click) -> None:
        event.stop()
        row = self._first + event.y
        if row < len(self.items):
            self.index = row
            self.accept()
        self.area.focus()

    # ---------- desenho ----------

    @property
    def rows(self) -> int:
        """Até um quarto da tela: a saída continua visível num terminal baixo."""
        return min(len(self.items), MAX_ROWS, max(2, self.app.size.height // 4))

    @property
    def _first(self) -> int:
        return max(0, min(self.index - self.rows + 1, len(self.items) - self.rows))

    def render(self) -> Text:
        width = self.content_size.width
        first = self._first
        shown = self.items[first:first + self.rows]
        column = min(max((cell_len(i.label) for i in shown), default=0), max(8, width // 2))
        lines = []
        for position, item in enumerate(shown, first):
            selected = position == self.index
            line = Text("❯ " if selected else "  ", accent_of(self), no_wrap=True, end="")
            label = Text(item.label, f"bold {accent_of(self)}" if selected else TOKENS["text-soft"])
            if item.detail:
                label.truncate(column, overflow="ellipsis", pad=True)
            line.append_text(label)
            if item.detail:
                line.append(f"  {item.detail}", TOKENS["text-muted"])
            line.truncate(width, overflow="ellipsis")
            lines.append(line)
        return Text("\n").join(lines)
