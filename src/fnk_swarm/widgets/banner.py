"""Empty state: lockup tipográfico FNK + assinatura SWARM, responsivo ao tamanho.

FNK em bloco branco com extrusão 3D laranja (sólida, sem pontilhado) e, logo abaixo,
a assinatura `━━━◆  S  W  A  R  M  ◆━━━`.

Três níveis, escolhidos pelo tamanho do próprio widget (a arte nunca passa de width - 4):
- full:    width >= 72 e height >= 22 -> FNK em bloco (branco + contorno 3D laranja) + assinatura
- compact: width >= 46 e height >= 14 -> FNK slim de 3 linhas + assinatura, sem extrusão
- minimal: o resto -> "◆ FNK SWARM" + subtítulo curto
A mensagem é branca com as teclas 'n' e 'a' em laranja.
"""

from __future__ import annotations

from rich.style import Style
from rich.text import Text
from textual import events
from textual.widget import Widget

FULL_MIN = (72, 22)
COMPACT_MIN = (46, 14)

SIGNATURE = "━━━◆  S  W  A  R  M  ◆━━━"

# Uma célula: (caractere, classe de estilo sem o prefixo "banner--"; "" = sem estilo).
Cell = tuple[str, str]
Row = list[Cell]
Grid = list[Row]

# Mensagens como trechos (texto, estilo): 'n' e 'a' em laranja.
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

# ---------- FNK em bloco (cada pixel = 2 colunas) ----------

BLOCK_LETTERS = {
    "F": ["######", "##....", "##....", "#####.", "##....", "##....", "##...."],
    "N": ["##...##", "###..##", "####.##", "##.####", "##..###", "##...##", "##...##"],
    "K": ["##...##", "##..##.", "##.##..", "####...", "##.##..", "##..##.", "##...##"],
}
PIXEL_W = 2
LETTER_GAP = 1  # em pixels

# ---------- FNK slim (3 linhas, traço de caixa) ----------

SLIM_LETTERS = {
    "F": ["┏━━╸", "┣━╸ ", "╹   "],
    "N": ["┏┓ ╻", "┃┗┓┃", "╹ ┗┛"],
    "K": ["╻ ┏╸", "┣━┫ ", "╹ ┗╸"],
}


def rasterize_block(word: str = "FNK") -> list[str]:
    """Bitmap do lockup em colunas de terminal ('#' cheio, ' ' vazio)."""
    rows = len(BLOCK_LETTERS["F"])
    lines = [""] * rows
    for i, ch in enumerate(word):
        gap = "." * LETTER_GAP if i < len(word) - 1 else ""
        for r in range(rows):
            lines[r] += BLOCK_LETTERS[ch][r] + gap
    return ["".join(("#" if px == "#" else " ") * PIXEL_W for px in line) for line in lines]


def build_lockup(word: str = "FNK") -> Grid:
    """FNK branco com contorno 3D laranja: extrusão sólida de 1 linha × 1 coluna (sem pontilhado).

    Abaixo de uma célula branca a extrusão usa meio bloco (`▀`) para a aresta inferior ficar fina;
    na lateral direita usa bloco cheio (`█`).
    """
    bitmap = rasterize_block(word)
    h, w = len(bitmap), len(bitmap[0])
    grid: Grid = [[(" ", "")] * (w + 1) for _ in range(h + 1)]
    for r in range(h):
        for c in range(w):
            if bitmap[r][c] == "#":
                grid[r][c] = ("█", "fill")
    for r in range(h):
        for c in range(w):
            if bitmap[r][c] != "#":
                continue
            rr, cc = r + 1, c + 1
            if grid[rr][cc] == (" ", ""):
                under_fill = grid[rr - 1][cc][1] == "fill"
                grid[rr][cc] = ("▀" if under_fill else "█", "extrude")
    return grid


def build_slim(word: str = "FNK") -> Grid:
    grid: Grid = [[], [], []]
    for i, ch in enumerate(word):
        for r in range(3):
            if i:
                grid[r].append((" ", ""))
            grid[r].extend((c, "slim" if c != " " else "") for c in SLIM_LETTERS[ch][r])
    return grid


def build_signature() -> Row:
    """`━━━◆` e `◆━━━` em laranja; as letras de SWARM em branco."""
    return [(ch, "signature" if ch.isalpha() else ("rule" if ch != " " else "")) for ch in SIGNATURE]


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


def grid_width(grid: Grid) -> int:
    return max((len(row) for row in grid), default=0)


class Banner(Widget):
    """Lockup centralizado (horizontal e vertical) que se refaz a cada redimensionamento."""

    COMPONENT_CLASSES = {
        "banner--fill",
        "banner--extrude",
        "banner--slim",
        "banner--rule",
        "banner--signature",
        "banner--accent",
        "banner--message",
        "banner--key",
    }

    def __init__(self, *, id: str | None = None, classes: str | None = None) -> None:
        super().__init__(id=id, classes=classes)
        self.tier = "full"

    def on_resize(self, event: events.Resize) -> None:
        self.refresh()

    def _layouts(self, width: int, height: int) -> list[tuple[str, Grid]]:
        """Candidatos do mais rico ao mais simples; o primeiro que cabe vence."""
        blank: Row = []
        signature = build_signature()
        msg = wrap_cells(MESSAGE, max(10, min(width - 4, 72)))
        out: list[tuple[str, Grid]] = []
        if width >= FULL_MIN[0] and height >= FULL_MIN[1]:
            out.append(("full", [*build_lockup(), blank, signature, blank, blank, *msg]))
        if width >= COMPACT_MIN[0] and height >= COMPACT_MIN[1]:
            out.append(("compact", [*build_slim(), blank, signature, blank, *msg]))
        minimal_head: Row = [("◆ FNK", "accent"), (" ", ""), ("SWARM", "signature")]
        out.append(("minimal", [minimal_head, blank, *wrap_cells(SHORT_MESSAGE, max(10, width - 4))]))
        return out

    def choose(self, width: int, height: int) -> tuple[str, Grid]:
        for tier, rows in self._layouts(width, height):
            fits = all(len(row) <= width - 4 for row in rows) and len(rows) <= height
            if tier == "minimal" or fits:
                return tier, rows
        raise AssertionError("unreachable")

    def render(self) -> Text:
        width, height = self.size.width, self.size.height
        if width <= 0 or height <= 0:
            return Text()
        self.tier, rows = self.choose(width, height)
        cache: dict[str, Style] = {}

        def style(name: str) -> Style:
            if not name:
                return Style()
            if name not in cache:
                cache[name] = self.get_component_rich_style(f"banner--{name}")
            return cache[name]

        top = max(0, (height - len(rows)) // 2)
        out = Text(no_wrap=True, overflow="crop", end="")
        out.append("\n" * top)
        visible = rows[: max(0, height - top)]
        for i, row in enumerate(visible):
            # Cada linha centraliza pela própria largura; as linhas de um bloco de arte têm a
            # mesma largura, então o bloco inteiro fica alinhado.
            out.append(" " * max(0, (width - len(row)) // 2))
            for ch, name in row:
                out.append(ch, style(name))
            if i < len(visible) - 1:
                out.append("\n")
        return out
