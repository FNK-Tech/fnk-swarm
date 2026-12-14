"""Empty state: lockup tipográfico FNK + assinatura SWARM, renderizado com Rich markup.

Blocos `█`, o losango `◆` e as letras em branco puro negrito; sombra e moldura
(`╔ ╗ ╚ ╝ ═ ║ ◢ ◣ ◤ ◥ ╭ ╮ ╰ ╯ ─ ━`) na cor de acento atual (padrão laranja FNK).

Abaixo, só a instrução inicial (teclas 'n' e ',' no acento). O idioma é escolhido na
aba Settings (não há seletor nem atalho `l` no banner).

Três níveis, escolhidos pelo tamanho do próprio widget (a arte nunca passa de width - 4):
full (selo + FNK + assinatura), compact (FNK + assinatura), minimal (`◆ FNK SWARM`).
Toda largura é medida com `rich.cells.cell_len` (CJK ocupa 2 colunas), nunca com `len()`.
"""

from __future__ import annotations

import re

from rich.cells import cell_len
from rich.markup import escape
from rich.text import Text
from textual import events
from textual.widget import Widget

from fnk_swarm.core.i18n import DEFAULT_LANGUAGE, t
from fnk_swarm.styles.theme import PALETTE, TOKENS
from fnk_swarm.widgets._tr import accent_of, lang_of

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

# Teclas destacadas na instrução: placeholder do i18n -> texto exibido.
KEY_TOKENS = {"new": "'n'", "settings": "','"}
_PLACEHOLDER = re.compile(r"\{(new|settings)\}")

# Uma célula: (caractere, classe de estilo; "" = sem estilo).
Cell = tuple[str, str]
Row = list[Cell]
Grid = list[Row]


def styles(accent: str = PALETTE["primary"]) -> dict[str, str]:
    """Estilo Rich de cada classe de célula."""
    return {
        "white": f"bold {TOKENS['text']}",
        "orange": accent,
        "message": TOKENS["text"],
        "key": f"bold {accent}",
    }


STYLES = styles()


def classify(ch: str) -> str:
    if ch in ORANGE_CHARS:
        return "orange"
    if ch in WHITE_CHARS or ch.isalpha():
        return "white"
    return ""


def row_width(row: Row) -> int:
    return sum(cell_len(ch) for ch, _ in row)


def grid_width(grid: Grid) -> int:
    return max((row_width(row) for row in grid), default=0)


def art(lines: list[str], width: int | None = None) -> Grid:
    """Linhas de arte como células, todas com a mesma largura (o bloco centraliza inteiro)."""
    width = width or max(cell_len(line) for line in lines)
    return [[(ch, classify(ch)) for ch in line + " " * (width - cell_len(line))] for line in lines]


def build_lockup(with_badge: bool = True) -> Grid:
    """Selo (opcional) + FNK em bloco, alinhados pela largura do FNK."""
    width = max(cell_len(line) for line in (*FNK_BLOCK, *BADGE))
    rows = art(BADGE, width) + [[(" ", "")] * width] if with_badge else []
    return rows + art(FNK_BLOCK, width)


# `◆ FNK SWARM`: a versão de uma linha para espaços estreitos.
MINIMAL_HEAD: Row = [("◆", "white"), (" ", ""), *[(c, "orange") for c in "FNK"],
                     (" ", ""), *[(c, "white") for c in "SWARM"]]


def build_signature() -> Row:
    return art([SIGNATURE])[0]


def message_chunks(lang: str, short: bool = False) -> list[Cell]:
    """Instrução traduzida com as teclas ('n' e ',') como trechos destacados."""
    template = t("banner.short" if short else "banner.instructions", lang)
    chunks: list[Cell] = []
    pos = 0
    for match in _PLACEHOLDER.finditer(template):
        if match.start() > pos:
            chunks.append((template[pos : match.start()], "message"))
        chunks.append((KEY_TOKENS[match.group(1)], "key"))
        pos = match.end()
    if pos < len(template):
        chunks.append((template[pos:], "message"))
    return chunks


def wrap_cells(chunks: list[Cell], width: int) -> Grid:
    """Quebra por palavras (ou entre ideogramas CJK) pela largura visual, mantendo estilos."""
    width = max(2, width)
    tokens: list[tuple[Row, bool]] = []  # (células, havia espaço antes)
    current: Row = []
    current_space = False
    pending_space = False
    for cell in ((ch, style) for text, style in chunks for ch in text):
        ch = cell[0]
        if ch == " ":
            if current:
                tokens.append((current, current_space))
                current = []
            pending_space = True
        elif cell_len(ch) > 1:  # CJK: cada ideograma pode quebrar linha
            if current:
                tokens.append((current, current_space))
                current = []
            tokens.append(([cell], pending_space))
            pending_space = False
        else:
            if not current:
                current_space, pending_space = pending_space, False
            current.append(cell)
    if current:
        tokens.append((current, current_space))

    lines: Grid = []
    line: Row = []
    used = 0
    for token, space in tokens:
        sep = 1 if (line and space) else 0
        w = row_width(token)
        if line and used + sep + w > width:
            lines.append(line)
            line, used, sep = [], 0, 0
        if sep:
            line.append((" ", ""))
            used += 1
        for cell in token:  # palavra maior que a linha: corta por caractere
            cw = cell_len(cell[0])
            if used + cw > width and line:
                lines.append(line)
                line, used = [], 0
            line.append(cell)
            used += cw
    if line:
        lines.append(line)
    return lines


def to_markup(row: Row, style_map: dict[str, str] | None = None) -> str:
    """Agrupa células de mesmo estilo em trechos `[estilo]...[/]`."""
    style_map = style_map or STYLES
    out: list[str] = []
    run_style, run = "", ""
    for ch, name in [*row, ("", "\0")]:
        if name != run_style and run:
            text = escape(run)
            out.append(f"[{style_map[run_style]}]{text}[/]" if run_style else text)
            run = ""
        run_style = name
        run += ch
    return "".join(out)


class Banner(Widget):
    """Lockup centralizado (horizontal e vertical) que se refaz a cada redimensionamento."""

    def __init__(self, *, id: str | None = None, classes: str | None = None) -> None:
        super().__init__(id=id, classes=classes)
        self.tier = "full"

    def on_resize(self, event: events.Resize) -> None:
        self.refresh()

    def _layouts(self, width: int, lang: str, no_agents: bool = False) -> list[tuple[str, Grid]]:
        """Candidatos do mais rico ao mais simples; o primeiro que cabe vence."""
        blank: Row = []
        avail = max(10, width - 4)
        signature = build_signature()
        msg = wrap_cells(message_chunks(lang), min(avail, 72))
        short = wrap_cells(message_chunks(lang, short=True), avail)
        if no_agents:
            warning: list[Cell] = [("✕ " + t("banner.no_agents", lang), "orange")]
            msg = [*msg, blank, *wrap_cells(warning, min(avail, 72))]
            short = [*short, blank, *wrap_cells(warning, avail)]
        return [
            ("full", [*build_lockup(True), blank, signature, blank, blank, *msg]),
            ("compact", [*build_lockup(False), blank, signature, blank, *msg]),
            ("minimal", [MINIMAL_HEAD, blank, *short]),
        ]

    def choose(
        self, width: int, height: int, lang: str = DEFAULT_LANGUAGE, no_agents: bool = False
    ) -> tuple[str, Grid]:
        for tier, rows in self._layouts(width, lang, no_agents):
            fits = all(row_width(row) <= width - 4 for row in rows) and len(rows) <= height
            if tier == "minimal" or fits:
                return tier, rows
        raise AssertionError("unreachable")

    def render(self) -> Text:
        width, height = self.size.width, self.size.height
        if width <= 0 or height <= 0:
            return Text()
        self.tier, rows = self.choose(width, height, lang_of(self), getattr(self.app, "agents_missing", False))
        style_map = styles(accent_of(self))
        top = max(0, (height - len(rows)) // 2)
        visible = rows[: max(0, height - top)]
        # Cada linha centraliza pela própria largura visual; as linhas de um bloco de arte
        # têm a mesma largura, então o bloco inteiro fica alinhado.
        lines = [" " * max(0, (width - row_width(row)) // 2) + to_markup(row, style_map) for row in visible]
        out = Text.from_markup("\n" * top + "\n".join(lines), end="")
        out.no_wrap = True
        out.overflow = "crop"
        return out


class SessionLogo(Widget):
    """Logo no topo da saída de cada sessão: FNK em bloco + assinatura; `◆ FNK SWARM` se não couber."""

    DEFAULT_CSS = "SessionLogo { height: auto; }"

    @staticmethod
    def rows(width: int) -> Grid:
        full = [*build_lockup(False), build_signature()]
        if grid_width(full) <= width:
            return full
        return [MINIMAL_HEAD]

    def get_content_height(self, container, viewport, width: int) -> int:
        return len(self.rows(width))

    def render(self) -> Text:
        style_map = styles(accent_of(self))
        out = Text.from_markup("\n".join(to_markup(r, style_map) for r in self.rows(self.size.width)), end="")
        out.no_wrap = True
        out.overflow = "crop"
        return out
