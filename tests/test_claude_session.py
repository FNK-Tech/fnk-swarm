"""Claude Code: um processo vivo por sessão (stream-json), retomado quando morre ou é parado."""

from __future__ import annotations

import asyncio
import re

import pytest

from fnk_swarm.app import FnkSwarmApp
from fnk_swarm.core.config import Settings
from fnk_swarm.core.models import Role, SessionStatus
from fnk_swarm.widgets.agent_panel import AgentPanel, CopyBar
from tests.conftest import FAKE, LIVE, WIDE, make_config


@pytest.fixture
def live_app(tmp_path, monkeypatch):
    store = tmp_path / "store"
    store.mkdir()
    monkeypatch.setenv("FAKE_STORE", str(store))

    def factory(**config):
        base = {"default_agent": "live", "auto_start_orchestrator": True, "orchestrator_prompt": "RULE-X"}
        return FnkSwarmApp(settings=Settings(), config=make_config(**{**base, **config}), agents=(LIVE, FAKE))
    return factory


async def until(condition, timeout: float = 20) -> None:
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.02)


async def ask(panel: AgentPanel, text: str) -> str:
    runs = panel.session.runs
    assert await panel.send(text)
    await until(lambda: panel.session.runs > runs and not panel.session.is_busy)
    return panel.last_reply()


def orchestrator(app) -> AgentPanel:
    return app.panel_for(app.orchestrator)


def pid_in(reply: str) -> str:
    return re.search(r"pid=(\d+)", reply).group(1)


def commands(panel) -> list[str]:
    return [line for line in panel.transcript if line.startswith("$ ")]


async def test_two_messages_share_one_process_and_context(live_app):
    app = live_app()
    statuses = []
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        assert panel._live is None  # nada roda ao abrir
        original = panel._set_status
        panel._set_status = lambda status: (statuses.append((status, panel.last_reply())), original(status))
        first = await ask(panel, "primeira ✓")
        launched = panel._live.pid
        second = await ask(panel, "recall blocks")
        # No Windows o python.exe do venv é um lançador: o pid dele difere do pid do agente.
        assert pid_in(first) == pid_in(second) and panel._live.pid == launched
        assert "primeira" in second and second.count("RULE-X") == 1
        assert "```text\nfaça ✓\n```" in second and panel.blocks == ["faça ✓"]
        assert "SUBAGENT" not in panel.plain_text() and "brand_new_event" not in panel.plain_text()
        assert len(commands(panel)) == 1 and "finished" not in panel.plain_text()
        assert [s for s, _ in statuses] == [SessionStatus.RUNNING, SessionStatus.READY] * 2
        assert statuses[-1][1] == second  # READY só com a resposta completa
        await pilot.pause()
        assert panel.query_one(CopyBar).region.height == 1


async def test_escape_stops_and_next_message_resumes(live_app):
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        await panel.send("slow")
        await until(lambda: "live: slow" in panel.last_reply())  # a conversa já existe
        stopped = panel._live
        assert panel.cancel_run()
        await until(lambda: not panel.session.is_busy and not stopped.running)
        assert panel.session.status is SessionStatus.READY
        reply = await ask(panel, "recall")
        assert panel.session.status is SessionStatus.READY
        assert pid_in(reply) != str(stopped.pid) and "slow" in reply
        assert "--resume" in reply
        assert reply.count("RULE-X") == 2  # a tarefa parada não conta: a regra vai de novo


async def test_process_dying_mid_turn_is_error_then_resumes(live_app):
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        await ask(panel, "die")
        assert panel.session.status is SessionStatus.ERROR
        assert "exited with code 5" in panel.plain_text()
        reply = await ask(panel, "recall")
        assert panel.session.status is SessionStatus.READY and "--resume" in reply and "die" in reply


async def test_process_killed_while_idle_is_replaced(live_app):
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        await ask(panel, "um")
        panel._live._proc._proc.kill()
        assert "um" in await ask(panel, "recall")  # sem esperar: a morte pode nem ter sido notada
        assert panel.session.status is SessionStatus.READY


async def test_first_message_failing_before_the_conversation_exists(live_app):
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        await ask(panel, "early")
        assert panel.session.status is SessionStatus.ERROR
        assert "--session-id" in await ask(panel, "oi")
        assert panel.session.status is SessionStatus.READY and len(commands(panel)) == 2


async def test_wrong_guess_about_the_conversation_is_corrected(live_app, tmp_path):
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        await ask(panel, "um")
        await panel._stop_live()
        panel._conversation = ""  # existe, mas o painel não sabe
        assert "um" in await ask(panel, "recall")
        assert panel.session.status is SessionStatus.READY and "already in use" not in panel.plain_text()
        await panel._stop_live()
        (tmp_path / "store" / panel.session.agent_session).unlink()  # sumiu: começa outra, com a regra
        assert "RULE-X" in await ask(panel, "recall")
        assert panel.session.status is SessionStatus.READY
        assert "No conversation found" in panel.plain_text()


async def test_error_result_keeps_the_process(live_app):
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        first = await ask(panel, "error")
        assert panel.session.status is SessionStatus.ERROR
        assert "✕ API Error: boom" in panel.plain_text()
        assert pid_in(await ask(panel, "oi")) == pid_in(first)
        assert panel.session.status is SessionStatus.READY


async def test_line_over_64kb_and_non_json_lines(live_app):
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        reply = await ask(panel, "big raw")
        assert panel.session.status is SessionStatus.READY
        assert "x" * 200_000 + "END" in reply
        await until(lambda: "plain stderr line ✓" in panel.plain_text())
        assert "plain stdout line" in panel.plain_text() and "plain" not in reply


async def test_unsolicited_turn_is_a_separate_reply(live_app):
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        await panel.send("bg")
        # o texto pode chegar antes de o painel fechar a vez anterior
        await until(lambda: "unsolicited answer" in panel.transcript and not panel.session.is_busy)
        assert panel.session.status is SessionStatus.READY
        reply = await ask(panel, "segunda")
        assert "live: segunda" in reply and "unsolicited" not in reply
        replies = [m.content.strip() for m in panel.session.messages if m.role is Role.AGENT]
        assert len(replies) == 3 and replies[1] == "unsolicited answer"


async def test_message_folded_into_an_unsolicited_turn(live_app):
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        await panel.send("fold")
        await until(lambda: "unsolicited answer" in panel.transcript and not panel.session.is_busy)
        reply = await ask(panel, "segunda")
        assert "live: segunda" in reply and "tail" not in reply and "unsolicited" not in reply
        assert "live: terceira" in await ask(panel, "terceira")


async def test_changing_arguments_restarts_keeping_the_conversation(live_app):
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        first = await ask(panel, "um")
        app.update_config(app.config.with_changes(orchestrator_mode="autonomous"))
        second = await ask(panel, "recall")
        assert pid_in(first) != pid_in(second) and "--auto" in second and "um" in second


async def test_changing_agent_stops_the_process(live_app):
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        await ask(panel, "um")
        live = panel._live
        panel.set_agent(FAKE)
        await until(lambda: not live.running)
        assert "fake: " in await ask(panel, "dois")


@pytest.mark.parametrize("prompt", ["oi", "slow"])
async def test_no_orphans_when_removing_the_panel_or_quitting(live_app, prompt):
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        instance = app.panel_for(await app.add_session(agent="live", title="a"))
        panels = [orchestrator(app), instance]
        for panel in panels:
            await panel.send(prompt)
        await until(lambda: all(f"live: {prompt}" in p.last_reply() for p in panels))
        if prompt == "oi":
            await until(lambda: not any(p.session.is_busy for p in panels))
        kept, removed = (p._live for p in panels)
        assert kept.running and removed.running
        await app.remove_session(instance.session.id)
        assert removed.returncode is not None and kept.running
    assert kept.returncode is not None
