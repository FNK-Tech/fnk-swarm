"""Caminhos locais, multiplataforma (Linux, Windows, macOS) via `platformdirs`.

Regra: dados do usuário (histórico SQLite, logs) e configurações vivem nos diretórios
do sistema, nunca dentro do repositório:

| SO      | dados (`user_data_dir`)                         | config (`user_config_dir`)                  |
|---------|-------------------------------------------------|---------------------------------------------|
| Linux   | `~/.local/share/fnk-swarm` (ou `$XDG_DATA_HOME`) | `~/.config/fnk-swarm` (ou `$XDG_CONFIG_HOME`) |
| Windows | `%LOCALAPPDATA%\\fnk-swarm`                      | `%LOCALAPPDATA%\\fnk-swarm`                  |
| macOS   | `~/Library/Application Support/fnk-swarm`       | `~/Library/Application Support/fnk-swarm`   |

Só `pathlib.Path`: nada de concatenar caminhos com "/" em string.
"""

from __future__ import annotations

from pathlib import Path

APP_NAME = "fnk-swarm"
DB_NAME = "fnk-swarm.db"
CONFIG_NAME = "config.json"

# Raiz do checkout quando rodando do código-fonte (src/fnk_swarm/core/paths.py -> raiz).
_SOURCE_ROOT = Path(__file__).resolve().parents[3]
REPO_ROOT: Path | None = _SOURCE_ROOT if (_SOURCE_ROOT / "pyproject.toml").is_file() else None


class UnsafeDataDirError(ValueError):
    """O diretório de dados apontaria para dentro do repositório."""


def default_data_dir() -> Path:
    import platformdirs  # só sem FNK_SWARM_DATA_DIR, que o app define para os agentes

    # appauthor=False evita a pasta dupla "fnk-swarm\fnk-swarm" no Windows.
    return Path(platformdirs.user_data_dir(APP_NAME, appauthor=False))


def default_config_dir() -> Path:
    import platformdirs

    return Path(platformdirs.user_config_dir(APP_NAME, appauthor=False))


def _refuse_repo(path: Path, what: str) -> Path:
    path = path.expanduser().resolve()
    if REPO_ROOT is not None and path.is_relative_to(REPO_ROOT.resolve()):
        raise UnsafeDataDirError(
            f"diretório de {what} {path} fica dentro do repositório ({REPO_ROOT}); "
            f"use o padrão do sistema ({default_data_dir()})"
        )
    return path


def resolve_data_dir(override: str | None = None) -> Path:
    """Resolve (sem criar) o diretório de dados, recusando caminhos dentro do repo."""
    return _refuse_repo(Path(override) if override else default_data_dir(), "dados")


def resolve_config_dir(override: str | None = None) -> Path:
    """Resolve (sem criar) o diretório de configuração, recusando caminhos dentro do repo."""
    return _refuse_repo(Path(override) if override else default_config_dir(), "configuração")


def config_file(config_dir: Path) -> Path:
    """`user_config_dir("fnk-swarm") / "config.json"`."""
    return config_dir / CONFIG_NAME


def spawn_queue_dir(data_dir: Path) -> Path:
    """Fila local do `fnk-swarm spawn` (um JSON por pedido)."""
    return data_dir / "spawn-queue"


def results_dir(data_dir: Path) -> Path:
    """Último resultado de cada instância, uma pasta por app aberto (`core/results.py`)."""
    return data_dir / "results"


def worktrees_dir(data_dir: Path) -> Path:
    """Git worktrees das instâncias (`<repo>-<hash>/<slug>`)."""
    return data_dir / "worktrees"


def db_path(data_dir: Path) -> Path:
    return data_dir / DB_NAME


def log_dir(data_dir: Path) -> Path:
    return data_dir / "logs"


def ensure_data_dir(path: Path) -> Path:
    """Cria o diretório (modo 0700 em POSIX; no Windows o ACL do perfil já restringe)."""
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path
