"""Abas superiores estilo pasta, conectadas à borda do painel principal.

Desenho (a aba ativa "abre" a borda superior do painel; o resto é um traço contínuo):

      ╭──────────╮ ╭──────╮ ╭──────────╮
      │ Terminal │ │ Diff │ │ Settings │
    ╭─╯          ╰─┴──────┴─┴──────────┴──────╮

O painel logo abaixo usa `border: round` sem `border-top`, então os cantos se encaixam.
Rótulos traduzidos (i18n); encolhem (completo -> inicial) conforme a largura, medida com
`cell_len` (CJK ocupa 2 colunas).
"""

from __future__ import annotations

from rich.cells import cell_len
from rich.style import Style
from rich.text import Text
from textual import events
from textual.message import Message
from textual.reactive import reactive
from textual.widget import Widget

from fnk_swarm.core.i18n import t
from fnk_swarm.widgets._tr import lang_of

VIEWS: tuple[str, ...] = ("terminal", "diff", "settings")


def label_sets(lang: str) -> tuple[dict[str, str], ...]:
    full = {view: t(f"tab.{view}", lang) for view in VIEWS}
    return full, {view: label[0] for view, label in full.items()}
LEFT = 2  # coluna onde a primeira aba começa
GAP = 1


class FolderTabs(Widget):
    COMPONENT_CLASSES = {
        "folder-tabs--line",
        "folder-tabs--active",
        "folder-tabs--inactive",
        "folder-tabs--label",
        "folder-tabs--label-active",
    }

    active: reactive[str] = reactive("terminal")

    class Changed(Message):
        def __init__(self, view: str) -> None:
            super().__init__()
            self.view = view

    def __init__(self, *, id: str | None = None) -> None:
        super().__init__(id=id)
        self._ranges: list[tuple[int, int, str]] = []

    def on_resize(self, event: events.Resize) -> None:
        self.refresh()

    def select(self, view: str) -> None:
        if view in VIEWS and view != self.active:
            self.active = view
            self.post_message(self.Changed(view))

    def cycle(self, step: int = 1) -> None:
        self.select(VIEWS[(VIEWS.index(self.active) + step) % len(VIEWS)])

    def on_click(self, event: events.Click) -> None:
        for start, end, view in self._ranges:
            if start <= event.x < end:
                self.select(view)
                return

    @staticmethod
    def labels_for(width: int, lang: str = "en") -> dict[str, str]:
        sets = label_sets(lang)
        for labels in sets:
            needed = LEFT + sum(cell_len(labels[v]) + 4 for v in VIEWS) + GAP * (len(VIEWS) - 1) + 2
            if needed <= width:
                return labels
        return sets[-1]

    def render(self) -> Text:
        width = self.size.width
        if width < 4:
            return Text()
        st = {
            name: self.get_component_rich_style(f"folder-tabs--{name}")
            for name in ("line", "active", "inactive", "label", "label-active")
        }
        blank = (" ", Style())
        top = [blank] * width
        mid = [blank] * width
        base = [("─", st["line"])] * width
        base[0] = ("╭", st["line"])
        base[-1] = ("╮", st["line"])

        self._ranges = []
        labels = self.labels_for(width, lang_of(self))
        x = LEFT
        for view in VIEWS:
            label = labels[view]
            tab_w = cell_len(label) + 4
            if x + tab_w > width - 1:
                break
            active = view == self.active
            edge = st["active" if active else "inactive"]
            text_style = st["label-active" if active else "label"]
            top[x] = ("╭", edge)
            top[x + tab_w - 1] = ("╮", edge)
            for c in range(x + 1, x + tab_w - 1):
                top[c] = ("─", edge)
            mid[x] = ("│", edge)
            mid[x + tab_w - 1] = ("│", edge)
            col = x + 1
            for ch in f" {label} ":
                mid[col] = (ch, text_style)
                for extra in range(1, cell_len(ch)):  # ideograma ocupa 2 colunas
                    mid[col + extra] = ("", text_style)
                col += cell_len(ch)
            if active:
                base[x] = ("╯", edge)
                base[x + tab_w - 1] = ("╰", edge)
                for c in range(x + 1, x + tab_w - 1):
                    base[c] = (" ", Style())
            else:
                base[x] = ("┴", st["line"])
                base[x + tab_w - 1] = ("┴", st["line"])
            self._ranges.append((x, x + tab_w, view))
            x += tab_w + GAP

        out = Text(no_wrap=True, overflow="crop", end="")
        for i, row in enumerate((top, mid, base)):
            for ch, style in row:
                out.append(ch, style)
            if i < 2:
                out.append("\n")
        return out
