"""Empty state: lockup tipográfico FNK + assinatura SWARM, renderizado com Rich markup.

Blocos `█`, o losango `◆` e as letras em branco puro negrito; sombra e moldura
(`╔ ╗ ╚ ╝ ═ ║ ◢ ◣ ◤ ◥ ╭ ╮ ╰ ╯ ─ ━`) em laranja. As cores vêm de `styles/theme.py`.

Três níveis, escolhidos pelo tamanho do próprio widget (a arte nunca passa de width - 4):
- full:    selo `◆ FNK` + FNK em bloco + assinatura
- compact: FNK em bloco + assinatura (sem o selo)
- minimal: "◆ FNK SWARM" + mensagem curta
A mensagem é branca com as teclas 'n' e 'a' em laranja.
"""

from __future__ import annotations

from rich.markup import escape
from rich.text import Text
from textual import events
from textual.widget import Widget

from fnk_swarm.styles.theme import TOKENS

BADGE = [
    "          ╭───────╮",
    "        ◢◤  ◆ FNK  ◥◣",
    "          ╰───────╯",
]

FNK_BLOCK = [
    "███████╗███╗   ██╗██╗  ██╗",
    "██╔════╝████╗  ██║██║ ██╔╝",
    "█████╗  ██╔██╗ ██║█████╔╝ ",
    "██╔══╝  ██║╚██╗██║██╔═██╗ ",
    "██║     ██║ ╚████║██║  ██╗",
    "╚═╝     ╚═╝  ╚═══╝╚═╝  ╚═╝",
]

SIGNATURE = "━━━━◆   S  W  A  R  M   ◆━━━━"

WHITE_CHARS = frozenset("█◆")
ORANGE_CHARS = frozenset("╔╗╚╝═║◢◣◤◥╭╮╰╯─━")

# Estilo Rich de cada classe de célula ("" = sem estilo).
STYLES = {
    "white": f"bold {TOKENS['text']}",
    "orange": TOKENS["primary"],
    "message": TOKENS["text"],
    "key": f"bold {TOKENS['primary']}",
}

# Uma célula: (caractere, classe de estilo; "" = sem estilo).
Cell = tuple[str, str]
Row = list[Cell]
Grid = list[Row]

MESSAGE: list[Cell] = [
    ("No agents or chats running yet. Press ", "message"),
    ("'n'", "key"),
    (" for a new AI chat or ", "message"),
    ("'a'", "key"),
    (" to spin up an agent!", "message"),
]
SHORT_MESSAGE: list[Cell] = [
    ("Press ", "message"),
    ("'n'", "key"),
    (" for chat or ", "message"),
    ("'a'", "key"),
    (" for agent", "message"),
]


def classify(ch: str) -> str:
    if ch in ORANGE_CHARS:
        return "orange"
    if ch in WHITE_CHARS or ch.isalpha():
        return "white"
    return ""


def art(lines: list[str], width: int | None = None) -> Grid:
    """Linhas de arte como células, todas com a mesma largura (o bloco centraliza inteiro)."""
    width = width or max(len(line) for line in lines)
    return [[(ch, classify(ch)) for ch in line.ljust(width)] for line in lines]


def build_lockup(with_badge: bool = True) -> Grid:
    """Selo (opcional) + FNK em bloco, alinhados pela largura do FNK."""
    width = max(len(line) for line in (*FNK_BLOCK, *BADGE))
    rows = art(BADGE, width) + [[(" ", "")] * width] if with_badge else []
    return rows + art(FNK_BLOCK, width)


def build_signature() -> Row:
    return art([SIGNATURE])[0]


def wrap_cells(chunks: list[Cell], width: int) -> Grid:
    """Quebra por palavras preservando o estilo de cada caractere."""
    chars = [(ch, style) for text, style in chunks for ch in text]
    words: list[Row] = []
    current: Row = []
    for cell in chars:
        if cell[0] == " ":
            if current:
                words.append(current)
                current = []
        else:
            current.append(cell)
    if current:
        words.append(current)
    lines: Grid = []
    line: Row = []
    for word in words:
        extra = len(word) + (1 if line else 0)
        if line and len(line) + extra > width:
            lines.append(line)
            line = []
        if line:
            line.append((" ", ""))
        line.extend(word[: max(1, width)])
    if line:
        lines.append(line)
    return lines


def to_markup(row: Row) -> str:
    """Agrupa células de mesmo estilo em trechos `[estilo]...[/]`."""
    out: list[str] = []
    run_style, run = "", ""
    for ch, name in [*row, ("", "\0")]:
        if name != run_style and run:
            text = escape(run)
            out.append(f"[{STYLES[run_style]}]{text}[/]" if run_style else text)
            run = ""
        run_style = name
        run += ch
    return "".join(out)


def grid_width(grid: Grid) -> int:
    return max((len(row) for row in grid), default=0)


class Banner(Widget):
    """Lockup centralizado (horizontal e vertical) que se refaz a cada redimensionamento."""

    def __init__(self, *, id: str | None = None, classes: str | None = None) -> None:
        super().__init__(id=id, classes=classes)
        self.tier = "full"

    def on_resize(self, event: events.Resize) -> None:
        self.refresh()

    def _layouts(self, width: int) -> list[tuple[str, Grid]]:
        """Candidatos do mais rico ao mais simples; o primeiro que cabe vence."""
        blank: Row = []
        signature = build_signature()
        msg = wrap_cells(MESSAGE, max(10, min(width - 4, 72)))
        minimal_head: Row = [("◆", "white"), (" ", ""), *[(c, "orange" if c != " " else "") for c in "FNK"],
                             (" ", ""), *[(c, "white") for c in "SWARM"]]
        return [
            ("full", [*build_lockup(True), blank, signature, blank, blank, *msg]),
            ("compact", [*build_lockup(False), blank, signature, blank, *msg]),
            ("minimal", [minimal_head, blank, *wrap_cells(SHORT_MESSAGE, max(10, width - 4))]),
        ]

    def choose(self, width: int, height: int) -> tuple[str, Grid]:
        for tier, rows in self._layouts(width):
            fits = all(len(row) <= width - 4 for row in rows) and len(rows) <= height
            if tier == "minimal" or fits:
                return tier, rows
        raise AssertionError("unreachable")

    def render(self) -> Text:
        width, height = self.size.width, self.size.height
        if width <= 0 or height <= 0:
            return Text()
        self.tier, rows = self.choose(width, height)
        top = max(0, (height - len(rows)) // 2)
        visible = rows[: max(0, height - top)]
        # Cada linha centraliza pela própria largura; as linhas de um bloco de arte têm a
        # mesma largura, então o bloco inteiro fica alinhado.
        lines = [" " * max(0, (width - len(row)) // 2) + to_markup(row) for row in visible]
        out = Text.from_markup("\n" * top + "\n".join(lines), end="")
        out.no_wrap = True
        out.overflow = "crop"
        return out
