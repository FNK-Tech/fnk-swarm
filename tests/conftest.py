from __future__ import annotations

import sys
from pathlib import Path

import pytest

from fnk_swarm.app import FnkSwarmApp
from fnk_swarm.core.agents import AgentSpec
from fnk_swarm.core.config import AppConfig, Settings

# Agente falso multiplataforma: lê o prompt do stdin (como `claude -p`) e responde ao pedido
# do usuário (a regra do Orquestrador, se vier junto, é ignorada).
# "slow" -> demora (para testar Esc); "fail" -> sai com código 3;
# "blocks" -> responde como o Orquestrador guiado (nome + prompt em bloco ```text).
FAKE_SCRIPT = """\
import sys, time
prompt = sys.stdin.read().split("<user_request>")[-1].replace("</user_request>", "").strip()
print("fake: " + prompt[:60], flush=True)
if "slow" in prompt:
    time.sleep(10)
if "fail" in prompt:
    sys.exit(3)
if "blocks" in prompt:
    print("Instance: auth-api")
    print("```text")
    print("Implemente o login com JWT ✓")
    print("```")
    print("Instance: db-schema")
    print("```text")
    print("Crie o schema do banco")
    print("com duas tabelas: users e sessions")
    print("```", flush=True)
print("◆ done 完了", flush=True)
"""
FAKE = AgentSpec("fake", sys.executable, ("-c", FAKE_SCRIPT), description="fake agent")
MISSING = AgentSpec("ghost", "definitely-not-a-real-agent-xyz")
AGENTS = (FAKE, MISSING)

WIDE = (130, 40)


def make_config(**overrides) -> AppConfig:
    base = {"default_agent": "fake", "auto_start_orchestrator": False}
    return AppConfig.from_dict({**base, **overrides})


def make_app(tmp_path: Path | None = None, *, persist: bool = False, poll: bool = False,
             **overrides) -> FnkSwarmApp:
    settings = Settings(data_dir=tmp_path / "data", config_dir=tmp_path / "config") if tmp_path else Settings()
    return FnkSwarmApp(settings=settings, config=make_config(**overrides), persist=persist,
                       agents=AGENTS, poll_spawn=poll)


def log_text(panel) -> str:
    """Texto puro de tudo o que a saída de um AgentPanel mostrou, na ordem."""
    return panel.plain_text()


async def new_instance(pilot, name: str | None = None) -> None:
    """`n` + modal de nome: Enter aceita o nome sugerido; `name` substitui (texto já selecionado)."""
    await pilot.press("n")
    await pilot.pause()
    if name:
        await pilot.press(*name)
    await pilot.press("enter")
    await pilot.pause()


@pytest.fixture
def app_factory(tmp_path):
    def factory(**kwargs):
        return make_app(tmp_path, **kwargs)
    return factory
