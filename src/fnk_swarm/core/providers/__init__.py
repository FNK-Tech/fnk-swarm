"""Providers de IA. Cada um expõe `stream(messages)` como iterador assíncrono de texto."""

from __future__ import annotations

from fnk_swarm.core.config import ConfigError, Settings
from fnk_swarm.core.providers.base import Provider, ProviderError
from fnk_swarm.core.providers.mock import MockProvider

__all__ = ["MockProvider", "Provider", "ProviderError", "create_provider"]


def create_provider(settings: Settings) -> Provider:
    if settings.provider == "mock":
        return MockProvider(delay=settings.mock_delay)
    raise ConfigError(
        f"provider {settings.provider!r} ainda não implementado; use FNK_SWARM_PROVIDER=mock"
    )
