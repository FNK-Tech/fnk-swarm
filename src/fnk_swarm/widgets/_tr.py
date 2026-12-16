"""Atalhos de i18n para widgets: idioma e acento vêm do app ativo (padrões sem app)."""

from __future__ import annotations

from textual.dom import DOMNode

from fnk_swarm.core.config import DEFAULT_RESPONSE_COLOR
from fnk_swarm.core.i18n import DEFAULT_LANGUAGE, t
from fnk_swarm.styles.theme import PALETTE


def lang_of(node: DOMNode) -> str:
    try:
        return getattr(node.app, "language", DEFAULT_LANGUAGE)
    except Exception:  # widget fora de um app (testes unitários)
        return DEFAULT_LANGUAGE


def accent_of(node: DOMNode) -> str:
    try:
        return getattr(node.app, "accent", PALETTE["primary"])
    except Exception:
        return PALETTE["primary"]


def response_color_of(node: DOMNode) -> str:
    try:
        return node.app.config.response_color
    except Exception:
        return DEFAULT_RESPONSE_COLOR


def tr(node: DOMNode, key: str, **kwargs: object) -> str:
    return t(key, lang_of(node), **kwargs)
