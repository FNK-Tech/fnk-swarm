from __future__ import annotations

import sys
from pathlib import Path

import pytest

from fnk_swarm.app import FnkSwarmApp
from fnk_swarm.core.agents import AgentSpec
from fnk_swarm.core.config import AppConfig, Settings

# Agente falso multiplataforma: lê o prompt do stdin (como `claude -p`) e responde.
# "slow" -> demora (para testar Esc); "fail" -> sai com código 3.
FAKE_SCRIPT = """\
import sys, time
prompt = sys.stdin.read().strip()
print("fake: " + prompt[:60], flush=True)
if "slow" in prompt:
    time.sleep(10)
if "fail" in prompt:
    sys.exit(3)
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
    """Texto visível do RichLog de um AgentPanel."""
    return "\n".join("".join(seg.text for seg in strip) for strip in panel.output.lines)


@pytest.fixture
def app_factory(tmp_path):
    def factory(**kwargs):
        return make_app(tmp_path, **kwargs)
    return factory
