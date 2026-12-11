"""FNK Swarm: TUI para gerenciar múltiplos chats de IA e orquestrar agentes de terminal."""

from __future__ import annotations

import sys

__version__ = "0.1.0"


def main() -> None:
    """Ponto de entrada do comando `fnk-swarm`."""
    from fnk_swarm.app import FnkSwarmApp
    from fnk_swarm.core.config import ConfigError, load_settings

    try:
        settings = load_settings()
        app = FnkSwarmApp(settings=settings)
    except ConfigError as exc:
        print(f"fnk-swarm: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
    app.run()
