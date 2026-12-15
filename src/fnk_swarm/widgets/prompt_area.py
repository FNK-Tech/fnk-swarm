"""Campo de texto das tarefas: várias linhas, altura automática, `Enter` envia.

Usado no painel da sessão e no modal `N`. O texto colado entra e aparece inteiro; a altura cresce
com o conteúdo até o `max-height` de quem usa o campo e depois ele rola por dentro.
"""

from __future__ import annotations

import contextlib
import re
from collections.abc import Callable

from textual import events
from textual.content import Content
from textual.geometry import Region
from textual.message import Message
from textual.strip import Strip
from textual.widgets import TextArea

# `\r` sozinho no nome: como o Textual devolve Shift/Alt+Enter no formato modifyOtherKeys (xterm, tmux).
NEWLINE_KEYS = frozenset({"shift+enter", "alt+enter", "ctrl+enter", "ctrl+j", "shift+\r", "\r"})
HOOK_KEYS = frozenset({"enter", "tab", "up", "down", "escape"})
# Tudo o que o `TextArea` trata como fim de linha (`str.splitlines`) vira `\n`.
_LINE_BREAKS = re.compile("\r\n?|[\v\f\x1c-\x1e\x85  ]")

# Sem o protocolo do kitty, o terminal manda Alt+Enter como ESC + CR, e o Textual entrega um
# `enter` comum, que enviaria a tarefa. Aqui ele vira `ctrl+j`. É um módulo interno do Textual:
# se mudar de lugar, só esse atalho se perde.
with contextlib.suppress(ImportError):
    from textual._ansi_sequences import ANSI_SEQUENCES_KEYS
    from textual.keys import Keys

    ANSI_SEQUENCES_KEYS.setdefault("\x1b\r", (Keys.ControlJ,))


def normalize(text: str) -> str:
    return _LINE_BREAKS.sub("\n", text)


class PromptArea(TextArea):
    """`TextArea` que envia com `Enter` (mensagem `Submitted`).

    Para um menu de autocomplete: `key_hook` recebe antes do campo as teclas de `HOOK_KEYS` e
    devolve True se a consumiu; `text`, `cursor_index` e `replace_span` dão texto, posição e edição,
    e `TextArea.Changed` / `SelectionChanged` avisam das mudanças.
    """

    class Submitted(Message):
        def __init__(self, area: PromptArea, value: str) -> None:
            super().__init__()
            self.area = area
            self.value = value

        @property
        def control(self) -> PromptArea:
            return self.area

    def __init__(self, placeholder: str = "", *, id: str | None = None) -> None:
        super().__init__(id=id, highlight_cursor_line=False)
        self.match_cursor_bracket = False  # não é um editor de código, e procurar o par custa caro
        self.key_hook: Callable[[str], bool] | None = None
        self.set_placeholder(placeholder)

    def set_placeholder(self, text: str) -> None:
        self.placeholder = Content(text)  # `Content`: um nome com `[x]` não é markup

    def set_text(self, text: str) -> None:
        """Troca todo o texto, com o cursor no fim; não dá para desfazer."""
        self.load_text(normalize(text))
        self.move_cursor(self.document.end)

    @property
    def cursor_index(self) -> int:
        """Posição do cursor como índice em `text`."""
        row, column = self.cursor_location
        return sum(len(line) + 1 for line in self.document.lines[:row]) + column

    def replace_span(self, start: int, end: int, text: str) -> None:
        """Troca `self.text[start:end]` por `text`, com o cursor logo depois; dá para desfazer."""
        self._insert(text, self._location(start), self._location(end))

    def _location(self, index: int) -> tuple[int, int]:
        before = self.text[:index]
        return before.count("\n"), len(before) - (before.rfind("\n") + 1)

    def _insert(self, text: str, start: tuple[int, int], end: tuple[int, int]) -> None:
        result = self.replace(normalize(text), start, end, maintain_selection_offset=False)
        self.move_cursor(result.end_location)

    def render_lines(self, crop: Region) -> list[Strip]:
        # Sessão fechada com um redesenho já na fila: o Textual apaga os estilos do `TextArea` ao
        # removê-lo, e desenhar sem eles derrubaria o app (KeyError).
        if not self.is_attached:
            return [Strip.blank(crop.width)] * crop.height
        return super().render_lines(crop)

    def on_key(self, event: events.Key) -> None:
        key = event.key
        if key in HOOK_KEYS and self.key_hook is not None and self.key_hook(key):
            pass
        elif key == "enter":
            self.post_message(self.Submitted(self, self.text))
        elif key in NEWLINE_KEYS:
            self._insert("\n", *self.selection)
        else:
            return
        event.stop()
        event.prevent_default()

    def on_paste(self, event: events.Paste) -> None:
        event.stop()
        event.prevent_default()
        if event.text:
            self._insert(event.text, *self.selection)

    def action_paste(self) -> None:
        """`Ctrl+V`: área de transferência interna (o terminal costuma capturar e mandar `Paste`)."""
        if self.app.clipboard:
            self._insert(self.app.clipboard, *self.selection)
