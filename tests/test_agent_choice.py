"""Escolha do agente: modais `n`/`N`, Orquestrador que segue o padrão e primeira execução."""

from __future__ import annotations

import contextlib

import pytest
from textual.widgets import Select
from textual.worker import WorkerCancelled

from fnk_swarm.app import FnkSwarmApp
from fnk_swarm.core import agents as agents_module
from fnk_swarm.core.agents import KNOWN_AGENTS, AgentSpec, first_available_agent
from fnk_swarm.core.models import SessionStatus
from fnk_swarm.widgets import NameScreen, SettingsView

from .conftest import FAKE, MISSING, WIDE, log_text, make_app, make_config, new_instance

OTHER = AgentSpec("other", FAKE.command, FAKE.args)


def make_multi(**overrides) -> FnkSwarmApp:
    return FnkSwarmApp(config=make_config(**overrides), agents=(FAKE, OTHER, MISSING))


async def settle(app, pilot) -> None:
    await app.workers.wait_for_complete()
    await pilot.pause()


async def save_default_agent(app, pilot, name: str) -> None:
    """Pela aba Settings, como o usuário: escolhe no Select e salva."""
    await pilot.press("comma")
    await pilot.pause()
    app.query_one(SettingsView).query_one("#set-agent", Select).value = name
    await pilot.press("ctrl+s")
    await pilot.pause()


async def test_n_picks_agent_with_keyboard():
    app = make_multi()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n")
        await pilot.pause()
        select = app.screen.query_one("#agent-select", Select)
        assert app.focused.id == "instance-name" and select.value == "fake"
        assert [str(label) for label, _ in select._options] == ["fake", "other", "ghost (not found)"]
        await pilot.press(*"api", "tab")
        assert app.focused is select
        await pilot.press("enter", "down")
        await pilot.press("escape")  # fecha só a lista, não o modal
        await pilot.pause()
        assert isinstance(app.screen, NameScreen) and select.value == "fake"
        await pilot.press("enter", "down", "enter")
        await pilot.pause()
        assert select.value == "other" and app.focused.id == "instance-name"
        await pilot.press("enter")
        await pilot.pause()
        session = app.active_session
        assert (session.title, session.agent) == ("api", "other")
        assert app.active_panel().spec is OTHER
        assert app.config.default_agent == "fake"


async def test_n_enter_keeps_default_and_rename_has_no_selector():
    app = make_multi(default_agent="other")
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        assert app.active_session.agent == "other"
        await pilot.press("escape", "r")
        await pilot.pause()
        assert isinstance(app.screen, NameScreen) and not app.screen.query(Select)
        await pilot.press(*"novo", "enter")
        await pilot.pause()
        assert (app.active_session.title, app.active_session.agent) == ("novo", "other")


async def test_shift_n_picks_agent():
    app = make_multi()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("N")
        await pilot.pause()
        assert app.focused.id == "agent-name"
        await pilot.press("tab", *"oi", "tab")
        assert app.focused.id == "agent-select"
        await pilot.press("enter", "down", "enter")
        await pilot.pause()
        assert app.focused.id == "initial-prompt"
        await pilot.press("enter")
        await settle(app, pilot)
        session = app.active_session
        assert session.agent == "other" and session.messages[0].content == "oi"
        assert session.status is SessionStatus.READY


async def test_custom_default_agent_is_listed():
    app = make_multi(default_agent="my-own-cli")
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n")
        await pilot.pause()
        assert app.screen.query_one("#agent-select", Select).value == "my-own-cli"
        assert app.agent_options()[-1] == ("my-own-cli (not found)", "my-own-cli")


async def test_default_agent_change_switches_idle_orchestrator_only():
    app = make_multi(auto_start_orchestrator=True)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        orchestrator = app.orchestrator
        await app.panel_for(orchestrator).send("oi")
        await settle(app, pilot)
        await new_instance(pilot)
        await pilot.press("escape")
        uuid = orchestrator.agent_session
        assert orchestrator.runs == 1
        await save_default_agent(app, pilot, "other")
        panel = app.panel_for(orchestrator)
        assert (orchestrator.agent, orchestrator.runs, panel.spec) == ("other", 0, OTHER)
        assert orchestrator.agent_session != uuid
        assert "Agent: other" in str(panel.query_one("#session-info").render())
        assert [s.agent for s in app.sessions.values()] == ["other", "fake"]
        # Salvar de novo sem trocar o agente não perde a conversa.
        uuid = orchestrator.agent_session
        app.update_config(app.config.with_changes(language="pt"))
        assert orchestrator.agent_session == uuid
        await panel.send("oi")
        await settle(app, pilot)
        assert orchestrator.status is SessionStatus.READY and orchestrator.runs == 1


async def test_default_agent_change_waits_for_running_orchestrator():
    app = make_multi(auto_start_orchestrator=True)
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        orchestrator = app.orchestrator
        panel = app.panel_for(orchestrator)
        await panel.send("slow")
        await pilot.pause()
        uuid = orchestrator.agent_session
        await save_default_agent(app, pilot, "other")
        assert orchestrator.status is SessionStatus.RUNNING
        assert (orchestrator.agent, orchestrator.agent_session, panel.spec) == ("fake", uuid, FAKE)
        # Vale o último pedido feito durante a tarefa.
        app.update_config(app.config.with_changes(default_agent="fake"))
        app.update_config(app.config.with_changes(default_agent="other"))
        panel.cancel_run()
        with contextlib.suppress(WorkerCancelled):
            await app.workers.wait_for_complete()
        await pilot.pause()
        assert orchestrator.status is SessionStatus.READY
        assert (orchestrator.agent, orchestrator.runs, panel.spec) == ("other", 0, OTHER)
        assert orchestrator.agent_session != uuid
        assert "Agent changed to other" in log_text(panel)


async def test_closing_orchestrator_with_pending_switch_is_safe():
    app = make_multi(auto_start_orchestrator=True)
    async with app.run_test(size=WIDE) as pilot:
        await app.panel_for(app.orchestrator).send("slow")
        await pilot.pause()
        assert app.orchestrator.is_busy
        app.update_config(app.config.with_changes(default_agent="other"))
        await app.remove_session(app.orchestrator.id)
        await pilot.pause(0.3)
        assert app.sessions == {}


@pytest.mark.parametrize("lang", ["en", "ja"])
@pytest.mark.parametrize("size", [(130, 38), (44, 16)], ids=["130x38", "44x16"])
@pytest.mark.parametrize("key", ["n", "N"])
@pytest.mark.parametrize("agent", ["aider", "claude"])  # só o segundo mostra modelo e MCP
async def test_selector_is_visible_and_fits(lang, size, key, agent):
    app = FnkSwarmApp(config=make_config(language=lang, default_agent=agent), agents=KNOWN_AGENTS)
    async with app.run_test(size=size) as pilot:
        await pilot.pause()
        await pilot.press(key)
        await pilot.pause()
        dialog = app.screen.query_one(".dialog")
        assert dialog.max_scroll_y == 0, "o diálogo precisa caber sem rolar"
        for widget in dialog.query("Label, Input, PromptArea, Select, SelectCurrent"):
            if agent == "aider" and any("-profile" in a.classes for a in widget.ancestors):
                continue
            assert widget.region.height >= 1 and widget.region.width > 0, widget
            assert dialog.region.contains_region(widget.region), widget
        assert app.screen.query_one("#agent-select").region.height == 1
        await pilot.press(*(["tab"] if key == "n" else ["tab", "tab"]), "enter")
        await pilot.pause()
        overlay = app.screen.query_one("SelectOverlay")
        assert overlay.region.height == len(KNOWN_AGENTS) + 2  # todos à vista, uma linha cada
        assert app.screen.region.contains_region(overlay.region)


def test_first_run_prefers_known_order(monkeypatch):
    installed = {"gemini", "aider"}
    monkeypatch.setattr(agents_module, "find_executable", lambda c: c if c in installed else None)
    assert first_available_agent() == "gemini"
    installed.remove("gemini")
    assert first_available_agent() == "aider"
    assert agents_module.FIRST_RUN_AGENTS == tuple(s.name for s in KNOWN_AGENTS)
