"""Regra do Orquestrador: vai ao agente junto com o pedido, sem aparecer na tela."""

from __future__ import annotations

import json
import sys
from dataclasses import replace

import pytest

from fnk_swarm.app import FnkSwarmApp
from fnk_swarm.core.agents import AgentSpec
from fnk_swarm.core.i18n import command_rules, default_orchestrator_prompt, t
from fnk_swarm.core.models import SessionStatus
from fnk_swarm.core.prompts import with_rule

from .conftest import WIDE, log_text, make_config

# Grava [argumentos, stdin] de cada execução num JSONL, sem ecoar nada na tela.
RECORDER = """\
import json, sys
text = sys.stdin.read().strip()
with open(sys.argv[1], "a", encoding="utf-8") as f:
    f.write(json.dumps([sys.argv[2:], text]) + "\\n")
print("ok", flush=True)
sys.exit(3 if "fail" in text else 0)
"""


class Recorder:
    def __init__(self, path) -> None:
        self.path = path
        self.plain = AgentSpec("plain", sys.executable, ("-c", RECORDER, str(path)))
        self.keeps = replace(self.plain, name="keeps", first_run_args=("first",), next_run_args=("next",))
        self.keeps2 = replace(self.keeps, name="keeps2")
        self.arg = replace(self.plain, name="arg", prompt_via="arg")

    def app(self, agent: str, **overrides) -> FnkSwarmApp:
        config = make_config(default_agent=agent, **{"auto_start_orchestrator": True, **overrides})
        return FnkSwarmApp(config=config, agents=(self.plain, self.keeps, self.keeps2, self.arg))

    @property
    def calls(self) -> list:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]

    @property
    def inputs(self) -> list[str]:
        return [text for _, text in self.calls]


@pytest.fixture
def recorder(tmp_path) -> Recorder:
    return Recorder(tmp_path / "calls.jsonl")


def ruled(rule: str, request: str, saver: str = "", lang: str = "en", mode: str = "guided") -> str:
    """Mensagem esperada do Orquestrador sem nenhuma instância aberta."""
    return with_rule(f"{rule}\n\n{command_rules(lang, mode)}\n\n{t('orchestrator.no_instances', lang)}", request, saver)


async def send(app, pilot, text: str, panel=None) -> None:
    await (panel or app.panel_for(app.orchestrator)).send(text)
    await app.workers.wait_for_complete()
    await pilot.pause()


@pytest.mark.parametrize("mode", ["guided", "autonomous"])
async def test_nothing_runs_on_open_and_rule_goes_with_first_message(recorder, mode):
    app = recorder.app("keeps", language="pt", orchestrator_mode=mode)
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause(0.3)
        assert recorder.calls == [] and app.orchestrator.status is SessionStatus.IDLE
        await pilot.press("i", *"oi", "enter")
        await pilot.pause()
        await app.workers.wait_for_complete()
        await pilot.pause()
        rule = default_orchestrator_prompt("pt", mode)
        assert recorder.inputs == [ruled(rule, "oi", lang="pt", mode=mode)]
        # Na tela e no histórico, só o que o usuário digitou.
        assert [m.content for m in app.orchestrator.messages] == ["oi", "ok\n"]
        text = log_text(app.panel_for(app.orchestrator))
        assert "❯ oi" in text and "orquestrador desta" not in text and "orchestrator_rules" not in text


async def test_rule_is_sent_once_per_conversation_when_cli_keeps_context(recorder):
    app = recorder.app("keeps", orchestrator_prompt="RULE A")
    async with app.run_test(size=WIDE) as pilot:
        for text in ("um", "dois"):
            await send(app, pilot, text)
        # Config salva vale na tarefa seguinte, uma vez só.
        app.update_config(app.config.with_changes(orchestrator_prompt="RULE B"))
        for text in ("três", "quatro"):
            await send(app, pilot, text)
        assert recorder.inputs == [ruled("RULE A", "um"), "dois", ruled("RULE B", "três"), "quatro"]
        assert [args for args, _ in recorder.calls] == [["first"], ["next"], ["next"], ["next"]]
        # Outro agente = outra conversa: a regra vai de novo.
        app.update_config(app.config.with_changes(default_agent="keeps2"))
        for text in ("cinco", "seis"):
            await send(app, pilot, text)
        assert recorder.inputs[4:] == [ruled("RULE B", "cinco"), "seis"]


async def test_rule_is_resent_after_failed_task(recorder):
    app = recorder.app("keeps", orchestrator_prompt="RULE")
    async with app.run_test(size=WIDE) as pilot:
        for text in ("fail", "de novo", "mais"):
            await send(app, pilot, text)
        assert recorder.inputs == [ruled("RULE", "fail"), ruled("RULE", "de novo"), "mais"]


async def test_rule_is_sent_every_time_without_continuity(recorder):
    app = recorder.app("plain", orchestrator_prompt="RULE")
    async with app.run_test(size=WIDE) as pilot:
        for text in ("um", "dois"):
            await send(app, pilot, text)
        assert recorder.inputs == [ruled("RULE", "um"), ruled("RULE", "dois")]


async def test_instances_never_get_the_rule(recorder):
    app = recorder.app("plain", orchestrator_prompt="RULE")
    async with app.run_test(size=WIDE) as pilot:
        session = await app.add_session(prompt="tarefa")
        await app.workers.wait_for_complete()
        await send(app, pilot, "outra", app.panel_for(session))
        assert recorder.inputs == ["tarefa", "outra"]


async def test_prompt_via_arg_gets_rule_and_closed_stdin(recorder):
    """O agente lê o stdin até o EOF: se ele ficasse aberto, a tarefa nunca terminaria."""
    app = recorder.app("arg", orchestrator_prompt="RULE")
    async with app.run_test(size=WIDE) as pilot:
        panel = app.panel_for(app.orchestrator)
        await panel.send("oi")
        for _ in range(100):
            await pilot.pause(0.05)
            if not app.orchestrator.is_busy:
                break
        assert app.orchestrator.status is SessionStatus.READY
        assert recorder.calls == [[[ruled("RULE", "oi")], ""]]
        assert "RULE" not in log_text(panel)  # nem na linha `$ comando`
