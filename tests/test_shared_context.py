"""Contexto inicial compartilhado: uma conversa-semente, e as sessões começam bifurcadas dela."""

from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from fnk_swarm.app import FnkSwarmApp
from fnk_swarm.core import agents, shared
from fnk_swarm.core.config import AppConfig, Settings
from fnk_swarm.core.models import SessionStatus
from fnk_swarm.core.shared import SEED_PROMPT, SharedContext, instruction_excludes

from .conftest import FORKS, LIVE, WIDE, make_config
from .test_results import until
from .test_worktree import git, repo  # noqa: F401 (fixture)


@pytest.fixture
def store(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "store"
    path.mkdir()
    monkeypatch.setenv("FAKE_STORE", str(path))
    return path


def conversations(store: Path) -> list[list[str]]:
    return [[json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()]
            for p in store.iterdir() if not p.name.startswith("go-")]


def forks_app(tmp_path, cwd, agent=FORKS, **config) -> FnkSwarmApp:
    config = {"light_context": False, **config}  # tudo carregado: o Orquestrador divide a semente das instâncias
    return FnkSwarmApp(Settings(data_dir=tmp_path / "data"), make_config(default_agent=agent.name, **config),
                       agents=(agent, LIVE), cwd=cwd, poll_spawn=True)


async def run(app, session, text: str) -> str:
    panel = app.panel_for(session)
    await until(lambda: not session.is_busy)
    runs = session.runs
    assert await panel.send(text)
    await until(lambda: session.runs > runs and not session.is_busy)
    return panel.last_reply()


async def test_sessions_fork_one_seed_and_worktrees_skip_repeated_instructions(tmp_path, store, repo):  # noqa: F811
    (repo / "CLAUDE.md").write_text("regras", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "md")
    app = forks_app(tmp_path, repo, auto_start_orchestrator=True)
    async with app.run_test(size=WIDE):
        assert conversations(store) == []  # nada roda ao abrir
        one, two = await app.add_session(title="a"), await app.add_session(title="b")
        await until(lambda: not one.is_busy and not two.is_busy)
        replies = await asyncio.gather(run(app, one, "um"), run(app, two, "dois"), run(app, app.orchestrator, "três"))
        firsts = [c[0] for c in conversations(store)]
        assert firsts == [SEED_PROMPT] * 4  # a semente e três bifurcações: uma semente só
        assert all("--fork-session" in r for r in replies)
        assert "-fork.json" in replies[0] and "--settings" not in replies[2]
        options = app.panel_for(one).fork_options
        settings = json.loads(Path(options[options.index("--settings") + 1]).read_text(encoding="utf-8"))
        assert settings == {"claudeMdExcludes": [(one.worktree.path / "CLAUDE.md").as_posix()]}
        reply = await run(app, one, "recall")  # mesma conversa, mesmo processo
        assert SEED_PROMPT in reply and "um" in reply and "dois" not in reply
        app.panel_for(one)._retire_live()
        assert "--resume" in await run(app, one, "de novo")  # retoma a própria conversa, não a semente
        assert len(conversations(store)) == 4


async def test_light_instances_share_a_seed_of_their_own(tmp_path, store, repo):  # noqa: F811
    app = forks_app(tmp_path, repo, auto_start_orchestrator=True, light_context=True)
    async with app.run_test(size=WIDE):
        assert "--fork-session" not in await run(app, app.orchestrator, "oi")  # o contexto dele é outro, e pequeno
        assert SEED_PROMPT not in [c[0] for c in conversations(store)]
        one, two = await app.add_session(title="a", prompt="um"), await app.add_session(title="b", prompt="dois")
        await until(lambda: all(s.runs == 1 and not s.is_busy for s in (one, two)))
        for session in (one, two):
            assert "--fork-session" in (reply := app.panel_for(session).last_reply())
            assert "--tools Bash,Read,Edit" in reply
        assert [c[0] for c in conversations(store)].count(SEED_PROMPT) == 3  # a semente e as duas bifurcações
        full = await app.add_session(title="c", light=False)
        assert "--tools" not in await run(app, full, "três")
        assert [c[0] for c in conversations(store)].count(SEED_PROMPT) == 5  # outro contexto, outra semente


async def test_lost_seed_falls_back_to_a_common_start(tmp_path, store):
    app = forks_app(tmp_path, tmp_path)
    async with app.run_test(size=WIDE):
        first = await app.add_session(worktree=False)
        assert "--fork-session" in await run(app, first, "um")
        for path in store.iterdir():
            if len(path.read_text(encoding="utf-8").splitlines()) == 1:
                path.unlink()  # a semente
        second = await app.add_session(worktree=False)
        reply = await run(app, second, "dois")
        assert "--session-id" in reply and "--fork-session" not in reply
        assert second.status is SessionStatus.READY
        assert "claudeMdExcludes" not in reply
        assert "No conversation found" not in "\n".join(app.panel_for(second).transcript)


@pytest.mark.parametrize("case", ["off", "cannot_fork", "seed_fails"])
async def test_without_a_seed_sessions_start_as_before(tmp_path, store, case, monkeypatch):
    if case == "seed_fails":
        monkeypatch.setattr(shared, "SEED_PROMPT", "error")
    agent = LIVE if case == "cannot_fork" else FORKS
    app = forks_app(tmp_path, tmp_path, agent=agent, share_context=case != "off")
    async with app.run_test(size=WIDE):
        session = await app.add_session(worktree=False)
        assert "--fork-session" not in await run(app, session, "um")
        assert session.status is SessionStatus.READY


def test_only_identical_copies_are_excluded(tmp_path):
    main, copy = tmp_path / "main", tmp_path / "copy"
    for folder in (main, copy):
        (folder / ".claude").mkdir(parents=True)
        (folder / "CLAUDE.md").write_text("igual", encoding="utf-8")
    (main / "AGENTS.md").write_text("a", encoding="utf-8")
    (copy / "AGENTS.md").write_text("b", encoding="utf-8")
    (copy / ".claude" / "CLAUDE.md").write_text("só aqui", encoding="utf-8")
    assert instruction_excludes(main, copy) == [(copy / "CLAUDE.md").as_posix()]


async def test_seed_is_renewed_when_it_expires_or_the_instructions_change(tmp_path, store, monkeypatch):
    created = []
    context = SharedContext(created.append)

    def argv(session: str) -> list[str]:
        return LIVE.argv("", session=session)

    first = await context.get(argv, tmp_path)
    assert first.cost == 0.25 and first.usage["output_tokens"] == 5
    assert await context.get(argv, tmp_path) is first
    (tmp_path / "CLAUDE.md").write_text("novo", encoding="utf-8")
    second = await context.get(argv, tmp_path)
    assert second is not first
    second.used_at -= second.ttl + 1
    third = await context.get(argv, tmp_path)
    assert third is not second and created == [first, second, third]
    context.forget(third)
    assert await context.get(argv, tmp_path) is None  # não insiste logo em seguida


async def test_cancelled_caller_does_not_stop_the_others(tmp_path, store):
    context = SharedContext()

    def argv(session: str) -> list[str]:
        return LIVE.argv("", session=session)

    impatient = asyncio.create_task(context.get(argv, tmp_path))
    patient = asyncio.create_task(context.get(argv, tmp_path))
    await asyncio.sleep(0.02)
    impatient.cancel()
    assert (await patient).id
    broken = await context.get(lambda session: ["/nao/existe"], tmp_path / "x")
    assert broken is None
    await context.close()


def test_claude_fork_arguments(monkeypatch):
    monkeypatch.setattr(agents, "find_executable", lambda cmd: Path(sys.executable))
    claude = agents.spec_for("claude")
    argv = claude.argv("", session="new", seed="old", options=("--settings", "f"))
    assert argv[1:7] == ["-p", "--resume", "old", "--fork-session", "--session-id", "new"]
    assert argv[-2:] == ["--settings", "f"]
    assert claude.argv("", session="new", seed="old", first_run=False)[1:4] == ["-p", "--resume", "new"]
    assert replace(claude, fork_args=()).fork_args == ()


def test_config_field_is_validated():
    assert AppConfig().share_context and AppConfig.from_dict({"share_context": "x"}).share_context
    assert not AppConfig.from_dict({"share_context": False}).share_context
