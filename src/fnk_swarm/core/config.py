"""Configuração vinda exclusivamente de variáveis de ambiente (.env opcional)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

from fnk_swarm.core.paths import UnsafeDataDirError, resolve_config_dir, resolve_data_dir


class ConfigError(Exception):
    """Configuração inválida; a mensagem é segura para exibir (nunca contém segredos)."""


@dataclass(frozen=True)
class Settings:
    provider: str = "mock"
    mock_delay: float = 0.03
    data_dir: Path | None = None
    config_dir: Path | None = None

    @staticmethod
    def api_key(env_name: str) -> str | None:
        """Lê uma chave de API do ambiente. Nunca logar nem persistir o valor."""
        value = os.environ.get(env_name, "").strip()
        return value or None


def load_settings() -> Settings:
    # usecwd: procura o .env a partir do diretório atual, não do pacote instalado.
    # encoding explícito: no Windows o padrão seria cp1252.
    load_dotenv(find_dotenv(usecwd=True), override=False, encoding="utf-8")

    raw_delay = os.environ.get("FNK_SWARM_MOCK_DELAY", "0.03")
    try:
        mock_delay = max(0.0, float(raw_delay))
    except ValueError as exc:
        raise ConfigError(f"FNK_SWARM_MOCK_DELAY inválido: {raw_delay!r}") from exc

    try:
        data_dir = resolve_data_dir(os.environ.get("FNK_SWARM_DATA_DIR") or None)
        config_dir = resolve_config_dir(os.environ.get("FNK_SWARM_CONFIG_DIR") or None)
    except UnsafeDataDirError as exc:
        raise ConfigError(str(exc)) from exc

    return Settings(
        provider=os.environ.get("FNK_SWARM_PROVIDER", "mock").strip().lower() or "mock",
        mock_delay=mock_delay,
        data_dir=data_dir,
        config_dir=config_dir,
    )
