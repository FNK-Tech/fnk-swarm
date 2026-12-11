from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Protocol

from fnk_swarm.core.models import Message


class ProviderError(Exception):
    """Falha do provider; a mensagem é exibida ao usuário (nunca inclua chaves)."""


class Provider(Protocol):
    name: str
    models: tuple[str, ...]  # o primeiro é o padrão

    def stream(self, messages: Sequence[Message], *, model: str | None = None) -> AsyncIterator[str]:
        """Devolve a resposta do assistente em pedaços, na ordem."""
        ...
