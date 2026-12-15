"""Atividade do agente na aba Terminal: uma linha por ferramenta e a linha viva da vez em curso.

As duas têm altura 1 e são desenhadas já cortadas na largura atual (`cell_len`), então atualizar
um passo redesenha só a linha dele, sem refazer o layout da saída.
"""

from __future__ import annotations

from time import monotonic

from rich.cells import cell_len
from rich.text import Text
from textual.widget import Widget

from fnk_swarm.core.stream import Step, StepState, elapsed
from fnk_swarm.styles.theme import TOKENS, secondary_for
from fnk_swarm.widgets._tr import accent_of, tr

SYMBOLS = {StepState.RUNNING: "◆", StepState.OK: "✓", StepState.ERROR: "✕", StepState.STOPPED: "■"}
MIN_PATH = 8


def crop_left(text: str, width: int) -> str:
    """Corta o começo (num caminho, o fim é o que identifica o arquivo)."""
    if cell_len(text) <= width:
        return text
    while text and cell_len(text) > width - 1:
        text = text[1:]
    return "…" + text


class StepLine(Widget):
    """`✓ Read src/app.py  L1-42`; passo de subagente sai recuado: `  ↳ ✓ Bash ls  (descrição)`."""

    def __init__(self, step: Step, depth: int = 0, agent: str = "") -> None:
        super().__init__(classes="step")
        self.step = step
        self.depth = min(depth, 3)
        self.agent = agent  # descrição do subagente dono do passo

    @property
    def prefix(self) -> str:
        return "  " * self.depth + ("↳ " if self.depth else "")

    def plain(self) -> str:
        return self._line(None).plain

    def _line(self, width: int | None) -> Text:
        step, muted = self.step, TOKENS["text-muted"]
        accent = accent_of(self)
        color = {StepState.RUNNING: accent, StepState.ERROR: secondary_for(accent)}.get(step.state, muted)
        line = Text(no_wrap=True, end="")
        line.append(self.prefix, muted)
        line.append(f"{SYMBOLS[step.state]} ", color)
        line.append(step.name, muted if self.depth else f"bold {TOKENS['text-soft']}")
        if step.target:
            target = step.target
            if width is not None and step.is_path:
                target = crop_left(target, max(MIN_PATH, width - line.cell_len - 1))
            line.append(f" {target}", muted)
        if step.detail:
            line.append(f"  {step.detail}", color)
        if self.agent:
            line.append(f"  ({self.agent})", muted)
        if width is not None:
            line.truncate(width, overflow="ellipsis")
        return line

    def render(self) -> Text:
        return self._line(self.content_size.width)


class ActivityLine(Widget):
    """`◐ Bash npm test  0:12` enquanto a vez está em curso; some ao terminar."""

    FRAMES = "◐◓◑◒"

    def __init__(self) -> None:
        super().__init__(id="activity")
        self.display = False
        self.step: Step | None = None
        self._since = 0.0

    def start(self) -> None:
        if not self.display:
            self._since = monotonic()
            self.display = True

    def stop(self) -> None:
        self.display = False

    def show_step(self, step: Step | None) -> None:
        self.step = step
        self.refresh()

    def render(self) -> Text:
        seconds = monotonic() - self._since
        clock = f"  {elapsed(seconds)}"
        width = self.content_size.width
        line = Text(no_wrap=True, end="")
        line.append(f"{self.FRAMES[int(seconds) % len(self.FRAMES)]} ", accent_of(self))
        if self.step is None:
            line.append(tr(self, "status.running"), TOKENS["text-muted"])
        else:
            room = max(MIN_PATH, width - line.cell_len - cell_len(f"{self.step.name} {clock}"))
            target = crop_left(self.step.target, room) if self.step.is_path else self.step.target
            line.append(f"{self.step.name} {target}".rstrip(), TOKENS["text-soft"])
        line.truncate(max(0, width - cell_len(clock)), overflow="ellipsis")
        line.append(clock, TOKENS["text-muted"])
        line.truncate(width)
        return line
