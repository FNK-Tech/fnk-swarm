"""Limite de uso do plano (janela de 5 horas, semanal), lido do stream-json do Claude Code.

O CLI emite `rate_limit_event` com `status` (`allowed`, `allowed_warning`, `rejected`) e `resetsAt`
(segundos desde 1970). Batido o limite, a vez acaba num `result` com `is_error` e um texto como
"You've hit your 5-hour limit · resets 5:30pm (America/Sao_Paulo)". Um 429 passageiro da API não é
isso: sem o evento `rejected` e sem esse texto, continua sendo um erro comum.
"""

from __future__ import annotations

import re
import time
from collections.abc import Mapping
from typing import Any

_HIT = re.compile(r"\bhit your\b.{0,40}\blimit\b|\busage limit reached\b", re.I)
_WINDOWS = ((re.compile(r"5-hour", re.I), "five_hour"), (re.compile(r"week|7-day", re.I), "seven_day"))
# Folga depois da hora informada: o servidor pode demorar a liberar.
RESUME_GRACE = 60.0


def _seconds(value: object) -> float | None:
    return float(value) if type(value) in (int, float) and value > 0 else None


class LimitWatch:
    """Último estado do limite visto por uma sessão."""

    def __init__(self) -> None:
        self._info: Mapping[str, Any] = {}

    def feed(self, event: Mapping[str, Any]) -> None:
        info = event.get("rate_limit_info")
        if isinstance(info, dict):
            self._info = info

    def hit(self, text: str) -> bool:
        """O erro com este texto é o limite de uso?"""
        return self._info.get("status") == "rejected" or bool(_HIT.search(text))

    def resets_at(self, text: str) -> float | None:
        """Quando libera; None = desconhecido (só se retoma por comando)."""
        if self._info.get("status") != "rejected":
            windows = self._info.get("unifiedWindows")
            for pattern, name in _WINDOWS:
                window = windows.get(name) if isinstance(windows, dict) else None
                if pattern.search(text) and isinstance(window, dict):
                    return _seconds(window.get("resetsAt"))
            if re.search(r"week", text, re.I):
                return None  # a hora conhecida é a de outra janela
        return _seconds(self._info.get("resetsAt"))

    def clear(self) -> None:
        """Uma vez deu certo: a recusa anterior não vale mais."""
        if self._info.get("status") == "rejected":
            self._info = {}


def clock(moment: float) -> str:
    """Hora local; com a data, se não for nas próximas 24 horas."""
    soon = moment - time.time() < 24 * 60 * 60
    return time.strftime("%H:%M" if soon else "%Y-%m-%d %H:%M", time.localtime(moment))
