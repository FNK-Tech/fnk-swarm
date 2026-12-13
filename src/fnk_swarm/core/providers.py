"""Providers de IA. Cada um expõe `stream(messages)` como iterador assíncrono de texto.

Provider novo = classe com `name`, `models` (o primeiro é o padrão) e
`async def stream(messages, *, model=None) -> AsyncIterator[str]`, registrada em
`create_provider`. Erros esperados viram `ProviderError` (mensagem segura para a UI);
cancelamento chega como `asyncio.CancelledError`.
"""

from __future__ import annotations

import asyncio
import random
import re
from collections.abc import AsyncIterator, Sequence
from typing import Protocol

from fnk_swarm.core.config import ConfigError, Settings
from fnk_swarm.core.models import Message, Role

__all__ = ["MockProvider", "Provider", "ProviderError", "create_provider"]


class ProviderError(Exception):
    """Falha do provider; a mensagem é exibida ao usuário (nunca inclua chaves)."""


class Provider(Protocol):
    name: str
    models: tuple[str, ...]  # o primeiro é o padrão

    def stream(self, messages: Sequence[Message], *, model: str | None = None) -> AsyncIterator[str]:
        """Devolve a resposta do assistente em pedaços, na ordem."""
        ...


# ---------- Mock ----------

_TOKEN = re.compile(r"\S+\s*|\s+")

_TEMPLATES = (
    """Got it: **{prompt}**

I'm the FNK Swarm *mock provider*. This reply streams token by token so we can check:

- incremental Markdown rendering
- the `● RUNNING` badge in the sidebar while I write
- interrupting with `Esc` at any time

Turn **{turn}** of this session.""",
    """Looking into **{prompt}**…

```python
async for chunk in provider.stream(session.history()):
    await stream.write(chunk)
```

When real providers are plugged in, only `stream()` changes; the UI stays the same. \
Turn **{turn}**.""",
    """Suggested plan for **{prompt}**:

1. Split the task across agents
2. Run each step in parallel
3. Merge the results back into this chat

> Tip: press `Esc` then `n` to open another chat and stream several conversations at once.""",
)


class MockProvider:
    """Provider falso para validar layout, navegação e streaming sem rede."""

    name = "mock"
    # mock-slow escreve 3x mais devagar: útil para ver vários streams em paralelo.
    models = ("mock-fast", "mock-slow")
    _SPEED = {"mock-fast": 1.0, "mock-slow": 3.0}

    def __init__(self, delay: float = 0.03, seed: int | None = None) -> None:
        self.delay = delay
        self._rng = random.Random(seed)

    async def stream(
        self, messages: Sequence[Message], *, model: str | None = None
    ) -> AsyncIterator[str]:
        delay = self.delay * self._SPEED.get(model or self.models[0], 1.0)
        user_msgs = [m for m in messages if m.role is Role.USER]
        prompt = user_msgs[-1].content.strip() if user_msgs else ""
        turn = len(user_msgs)

        if prompt.startswith("/error"):
            await asyncio.sleep(self.delay * 10)
            raise ProviderError("simulated failure from the mock provider (/error)")

        template = _TEMPLATES[(turn - 1) % len(_TEMPLATES)]
        text = template.format(prompt=prompt.replace("*", "") or "(empty)", turn=turn)
        for token in _TOKEN.findall(text):
            if delay:
                await asyncio.sleep(delay * self._rng.uniform(0.4, 1.6))
            else:
                await asyncio.sleep(0)
            yield token


def create_provider(settings: Settings) -> Provider:
    if settings.provider == "mock":
        return MockProvider(delay=settings.mock_delay)
    raise ConfigError(
        f"provider {settings.provider!r} ainda não implementado; use FNK_SWARM_PROVIDER=mock"
    )
