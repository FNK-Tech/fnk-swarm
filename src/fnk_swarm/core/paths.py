"""Caminhos de dados locais.

Regra: dados do usuário (histórico, bancos .db, logs) vivem em
~/.local/share/fnk-swarm/ (ou $XDG_DATA_HOME/fnk-swarm), nunca dentro do repositório.
"""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "fnk-swarm"

# Raiz do checkout quando rodando do código-fonte (src/fnk_swarm/core/paths.py -> raiz).
_SOURCE_ROOT = Path(__file__).resolve().parents[3]
REPO_ROOT: Path | None = _SOURCE_ROOT if (_SOURCE_ROOT / "pyproject.toml").is_file() else None


class UnsafeDataDirError(ValueError):
    """O diretório de dados apontaria para dentro do repositório."""


def default_data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base).expanduser() / APP_NAME


def resolve_data_dir(override: str | None = None) -> Path:
    """Resolve (sem criar) o diretório de dados, recusando caminhos dentro do repo."""
    path = Path(override).expanduser() if override else default_data_dir()
    path = path.resolve()
    if REPO_ROOT is not None and path.is_relative_to(REPO_ROOT):
        raise UnsafeDataDirError(
            f"diretório de dados {path} fica dentro do repositório ({REPO_ROOT}); "
            "use ~/.local/share/fnk-swarm"
        )
    return path


def ensure_data_dir(path: Path) -> Path:
    """Cria o diretório de dados com permissão 0700 (só o dono lê)."""
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path
