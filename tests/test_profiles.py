"""Perfil da instância (modelo e servidores MCP) e Orquestrador enxuto."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from pathlib import Path

import pytest
from textual.widgets import Select

from fnk_swarm.core import spawn
from fnk_swarm.core.shared import BRIEF_CHARS, project_brief
from fnk_swarm.widgets import AgentPanel

from .conftest import FAKE, FORKS, WIDE, make_config
from .test_results import board_app, cli, record_of, until  # noqa: F401 (fixture)
from .test_shared_context import conversations, forks_app, run, store  # noqa: F401 (fixture)
from .test_worktree import git, repo  # noqa: F401 (fixture)


def settings_of(options: tuple[str, ...]) -> dict:
    return json.loads(Path(options[options.index("--settings") + 1]).read_text(encoding="utf-8"))


async def test_profile_by_command(board_app, tmp_path):  # noqa: F811
    app = board_app()
    app.agent_specs, app.cwd = (FORKS, FAKE), tmp_path
    app.config = make_config(default_agent="forks", share_context=False)
    async with app.run_test(size=WIDE):
        args = ("new", "--main", "--name", "leve", "--model", "haiku", "--mcp", "none", "--prompt", "oi")
        assert (await asyncio.to_thread(cli, *args))[0] == 0
        await until(lambda: record_of(app).state == "ok")
        reply = app.panel_for(app.instances[0]).last_reply()
        assert "--model haiku --strict-mcp-config" in reply
        assert app.instances[0].agent_label == "forks/haiku" and "(forks/haiku)" in app.orchestrator_rule()
        assert (await asyncio.to_thread(cli, "new", "--main", "--mcp", "chrome-devtools, outro"))[0] == 0
        options = app.panel_for(app.instances[1]).options
        assert settings_of(options) == {"allowedMcpServers": [{"serverName": "chrome-devtools"}, {"serverName": "outro"}]}
        for option in (("--model", "x"), ("--mcp", "none")):
            code, text = await asyncio.to_thread(cli, "new", "--agent", "fake", *option)
            assert code == 2 and option[0] in text
        assert len(app.instances) == 2


def test_request_is_validated(tmp_path):
    for raw in ({"model": "--dangerously-skip-permissions"}, {"model": "a b"}, {"mcp": "none"}, {"mcp": [1]}):
        with pytest.raises(ValueError):
            spawn.parse({"type": "new", **raw})
    spawn.enqueue_new(tmp_path, model="anthropic/claude-haiku-5-5", mcp=[])
    assert spawn.drain(tmp_path) == [spawn.SpawnRequest(model="anthropic/claude-haiku-5-5", mcp=())]


async def test_seed_per_model_and_fallback_keeps_project_instructions(tmp_path, store, repo):  # noqa: F811
    (repo / "CLAUDE.md").write_text("regras", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "md")
    app = forks_app(tmp_path, repo)
    async with app.run_test(size=WIDE):
        one = await app.add_session(title="a", mcp=("x",))
        two = await app.add_session(title="b", model="haiku")
        for session in (one, two):
            assert "--fork-session" in await run(app, session, "oi")
        assert len(conversations(store)) == 4  # duas sementes, uma por modelo
        panel = app.panel_for(one)
        assert set(settings_of(panel.fork_options)) == {"allowedMcpServers", "claudeMdExcludes"}
        assert set(settings_of(panel.options)) == {"allowedMcpServers"}
        app.config = replace(app.config, share_context=False)
        app.panel_for(two)._retire_live()
        assert "-fork.json" in await run(app, two, "de novo")  # continua a conversa bifurcada
        app.panel_for(one).session.agent_session = "outra"  # conversa nova, agora sem a semente
        app.panel_for(one).session.runs = 0
        reply = await run(app, one, "oi")
        assert "--fork-session" not in reply and "-fork.json" not in reply  # lê o CLAUDE.md do worktree


async def test_lean_orchestrator(tmp_path, store):  # noqa: F811
    (tmp_path / "CLAUDE.md").write_text("# Projeto\nFaz coisas.", encoding="utf-8")
    app = forks_app(tmp_path, tmp_path, auto_start_orchestrator=True, lean_orchestrator=True)
    async with app.run_test(size=WIDE):
        reply = await run(app, app.orchestrator, "oi")
        assert "--tools Bash,Read" in reply and "--fork-session" not in reply
        assert "Faz coisas." in app.orchestrator_rule()
        options = app.panel_for(app.orchestrator).options
        assert settings_of(options) == {"claudeMdExcludes": [(tmp_path / "CLAUDE.md").as_posix()]}
        app.update_config(replace(app.config, lean_orchestrator=False))
        assert app.panel_for(app.orchestrator).options == () and "Faz coisas." not in app.orchestrator_rule()
        instance = await app.add_session(worktree=False)
        assert "--tools" not in await run(app, instance, "oi")


def test_brief_prefers_the_maintained_file(tmp_path):
    assert project_brief(tmp_path) == ""
    (tmp_path / "README.md").write_text("linha de texto\n" * 500, encoding="utf-8")
    brief = project_brief(tmp_path)
    assert len(brief) <= BRIEF_CHARS and brief.endswith("linha de texto")
    (tmp_path / ".fnk-swarm").mkdir()
    (tmp_path / ".fnk-swarm" / "brief.md").write_text("curto", encoding="utf-8")
    assert project_brief(tmp_path) == "curto"


@pytest.mark.parametrize("size", [WIDE, (44, 16)])
@pytest.mark.parametrize("key", ["n", "N"])
async def test_dialog_chooses_model_and_mcp(tmp_path, size, key):
    app = forks_app(tmp_path, tmp_path)
    app.agent_specs = (FORKS, FAKE)
    async with app.run_test(size=size) as pilot:
        await pilot.press(key)
        await pilot.pause()
        screen = app.screen
        for name, value in (("#model-select", "haiku"), ("#mcp-select", "none")):
            select = screen.query_one(name, Select)
            assert select.region.height == 1 and select.region.bottom <= size[1]
            select.value = value
            await pilot.pause()
            assert app.focused.id == screen.return_focus.lstrip("#")
        hint = screen.query_one(".dialog-hint")
        assert hint.region.height == 1 and hint.region.bottom <= size[1]
        assert screen.profile == ("haiku", ())
        screen.query_one("#agent-select", Select).value = "fake"  # este CLI não tem perfil
        await pilot.pause()
        assert screen.profile == (None, None) and not screen.query_one("#model-select").region.height
        screen.query_one("#agent-select", Select).value = "forks"
        await pilot.pause()
        assert screen.profile == (None, ())  # o modelo de outro agente não fica escolhido
        screen.query_one("#model-select", Select).value = "opus"
        await pilot.pause()
        if key == "N":
            await pilot.press("o", "i")
        await pilot.press("enter")
        await until(lambda: len(app.instances) == 1)
        assert (app.instances[0].model, app.instances[0].mcp) == ("opus", ())
        assert app.query(AgentPanel)


