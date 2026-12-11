"""Identidade visual FNK Tech: tokens (theme.py) e layout/estilo (main.tcss)."""

from pathlib import Path

from fnk_swarm.styles.theme import FNK_DARK, TOKENS

STYLES_DIR = Path(__file__).parent
MAIN_CSS = STYLES_DIR / "main.tcss"

__all__ = ["FNK_DARK", "MAIN_CSS", "STYLES_DIR", "TOKENS"]
