"""Fonte única dos tokens de cor da identidade FNK Tech (laranja e branco sobre preto).

`TOKENS` usa os mesmos nomes das variáveis declaradas no topo de `main.tcss`;
`tests/test_theme.py` garante que os dois lados nunca divergem.
"""

from __future__ import annotations

from textual.theme import Theme

TOKENS: dict[str, str] = {
    "background": "#080A0E",  # canvas, preto profundo
    "surface": "#0D1017",  # sidebar, painéis, input
    "raised": "#17191D",  # item realçado (neutro, sem tom azul)
    "line": "#24272C",  # divisores discretos (neutro)
    "primary": "#FF9900",  # laranja FNK: bordas, aba ativa, badges, atalhos, cursor
    "primary-dim": "#CC7A00",  # laranja secundário: abas inativas, estados secundários
    "text": "#FFFFFF",  # branco: logo, títulos, itens ativos
    "white": "#FFFFFF",  # alias de text utilizável em background/border ($text do Textual é "auto")
    "text-soft": "#E6EDF3",  # corpo de texto
    "muted": "#8B949E",  # subtítulos, dicas, itens inativos (~6:1 sobre surface)
    "ink": "#080A0E",  # texto sobre laranja
}

# Variáveis próprias (além das do Textual) para markup de Content e TCSS.
_CUSTOM = ("white", "raised", "line", "primary-dim", "text-soft", "muted", "ink")

FNK_DARK = Theme(
    name="fnk-dark",
    dark=True,
    primary=TOKENS["primary"],
    secondary=TOKENS["primary-dim"],
    accent=TOKENS["primary"],
    warning=TOKENS["primary"],
    error=TOKENS["primary-dim"],
    success=TOKENS["text"],
    foreground=TOKENS["text-soft"],
    background=TOKENS["background"],
    surface=TOKENS["surface"],
    panel=TOKENS["raised"],
    variables={
        **{name: TOKENS[name] for name in _CUSTOM},
        "block-cursor-background": TOKENS["raised"],
        "block-cursor-foreground": TOKENS["text"],
        "block-cursor-text-style": "bold",
        "block-cursor-blurred-background": "transparent",
        "block-cursor-blurred-foreground": TOKENS["text-soft"],
        "input-cursor-background": TOKENS["primary"],
        "input-cursor-foreground": TOKENS["ink"],
        "input-selection-background": f"{TOKENS['primary']} 35%",
        "scrollbar": TOKENS["line"],
        "scrollbar-hover": TOKENS["primary-dim"],
        "scrollbar-active": TOKENS["primary"],
        "scrollbar-background": TOKENS["background"],
        "scrollbar-background-hover": TOKENS["background"],
        "scrollbar-background-active": TOKENS["background"],
        "scrollbar-corner-color": TOKENS["background"],
        "border": TOKENS["primary"],
        "border-blurred": TOKENS["primary-dim"],
    },
)
