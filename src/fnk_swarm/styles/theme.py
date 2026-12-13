"""Fonte única dos tokens de cor da identidade FNK Tech (laranja e branco sobre preto).

`TOKENS` usa os mesmos nomes das variáveis declaradas no topo de `main.tcss`;
`tests/test_theme.py` garante que os dois lados nunca divergem.
"""

from __future__ import annotations

from textual.theme import Theme

# Paleta estrita: exatamente estas 7 cores (tests/test_theme.py falha com qualquer outro hex).
PALETTE: dict[str, str] = {
    "background": "#080A0E",  # preto profundo: canvas, transcript, footer
    "surface": "#0D1017",  # painéis: sidebar, input, mensagens do usuário, diálogos
    "primary": "#FF9900",  # laranja FNK: bordas ativas, badges, cursor, teclas de atalho
    "secondary": "#CC7A00",  # laranja secundário: abas/seções inativas, ERROR
    "text": "#FFFFFF",  # branco puro: títulos, logo, textos ativos
    "text-soft": "#E6EDF3",  # texto de leitura
    "text-muted": "#8B949E",  # hints e estados inativos
}

# Aliases (mesmos hex da paleta): `$text` do Textual vale "auto 87%" e quebra o parse em
# background/border, então use `$white`; `$ink` é o texto sobre laranja.
TOKENS: dict[str, str] = {
    **PALETTE,
    "white": PALETTE["text"],
    "ink": PALETTE["background"],
}

# Tons derivados por transparência (sem hex novo): realce de item focado e divisores.
RAISED = f"{PALETTE['text-muted']} 18%"
LINE = f"{PALETTE['text-muted']} 35%"

# Variáveis próprias (além das do Textual) para markup de Content e TCSS.
_CUSTOM = ("white", "secondary", "text-soft", "text-muted", "ink")

FNK_DARK = Theme(
    name="fnk-dark",
    dark=True,
    primary=TOKENS["primary"],
    secondary=TOKENS["secondary"],
    accent=TOKENS["primary"],
    warning=TOKENS["primary"],
    error=TOKENS["secondary"],
    success=TOKENS["text"],
    foreground=TOKENS["text-soft"],
    background=TOKENS["background"],
    surface=TOKENS["surface"],
    panel=TOKENS["surface"],
    variables={
        **{name: TOKENS[name] for name in _CUSTOM},
        "block-cursor-background": RAISED,
        "block-cursor-foreground": TOKENS["text"],
        "block-cursor-text-style": "bold",
        "block-cursor-blurred-background": "transparent",
        "block-cursor-blurred-foreground": TOKENS["text-soft"],
        "input-cursor-background": TOKENS["primary"],
        "input-cursor-foreground": TOKENS["ink"],
        "input-selection-background": f"{TOKENS['primary']} 35%",
        "scrollbar": LINE,
        "scrollbar-hover": TOKENS["secondary"],
        "scrollbar-active": TOKENS["primary"],
        "scrollbar-background": TOKENS["background"],
        "scrollbar-background-hover": TOKENS["background"],
        "scrollbar-background-active": TOKENS["background"],
        "scrollbar-corner-color": TOKENS["background"],
        "border": TOKENS["primary"],
        "border-blurred": TOKENS["secondary"],
    },
)
