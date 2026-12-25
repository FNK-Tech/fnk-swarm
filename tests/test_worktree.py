"""Worktree por instância, com repositórios git reais em tmp_path."""

from __future__ import annotations

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from textual.widgets import Select

from fnk_swarm.app import FnkSwarmApp
from fnk_swarm.core import spawn
from fnk_swarm.core import worktree as wt
from fnk_swarm.core.agents import AgentSpec
from fnk_swarm.core.config import Settings
from fnk_swarm.core.models import SessionStatus

from .conftest import WIDE, log_text, make_app, make_config

# Diz onde rodou e grava um arquivo ("write"), faz commit ("commit") ou demora ("slow").
PWD_SCRIPT = """\
import pathlib, subprocess, sys, time
prompt = sys.stdin.read()
print("cwd=" + str(pathlib.Path.cwd()), flush=True)
if "write" in prompt or "commit" in prompt:
    pathlib.Path("novo.txt").write_text("x", encoding="utf-8")
if "commit" in prompt:
    subprocess.run(["git", "add", "."], check=True)
    subprocess.run(["git", "commit", "-qm", "novo"], check=True)
if "slow" in prompt:
    time.sleep(30)
"""
PWD = AgentSpec("fake", sys.executable, ("-c", PWD_SCRIPT))


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          encoding="utf-8").stdout.strip()


def init_repo(path: Path) -> Path:
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.name", "Test")
    git(path, "config", "user.email", "test@example.com")
    git(path, "config", "commit.gpgsign", "false")
    return path


@pytest.fixture
def repo(tmp_path) -> Path:
    path = init_repo(tmp_path / "meu repo")
    (path / "sub").mkdir()
    (path / "sub" / "a.txt").write_text("a", encoding="utf-8")
    (path / ".gitignore").write_text(".env\n", encoding="utf-8")
    git(path, "add", ".")
    git(path, "commit", "-qm", "base")
    return path


@pytest.fixture
def data(tmp_path) -> Path:
    return tmp_path / "data"


def swarm(cwd: Path, data: Path | None) -> FnkSwarmApp:
    return FnkSwarmApp(settings=Settings(data_dir=data), config=make_config(), agents=(PWD,), cwd=cwd)


async def settle(app, pilot) -> None:
    for _ in range(3):  # preparar a pasta -> rodar a tarefa
        await app.workers.wait_for_complete()
        await pilot.pause()


def notices(app) -> str:
    return "\n".join(n.message for n in app._notifications)


# ---------- core ----------


@pytest.mark.parametrize(("name", "slug"), [
    ("agent-1", "agent-1"), ("Ação Rápida!", "acao-rapida"), ("登录 修复", "agent"), ("../../etc", "etc"),
    ("-rf", "rf"), ("x.lock", "x-lock"), ("CON", "agent-con"), ("a" * 64, "a" * wt.SLUG_MAX),
])
def test_slugify(name, slug):
    assert wt.slugify(name) == slug


def test_create_and_collision(repo, data):
    one = wt.create(repo, data, "API nova")
    assert one.path.is_relative_to((data / "worktrees").resolve()) and one.path.name == "api-nova"
    assert one.cwd == one.path and one.branch == "fnk/api-nova"
    assert wt.current_branch(one.path) == "fnk/api-nova" and wt.current_branch(repo) == "main"
    assert one.base == git(repo, "rev-parse", "HEAD") and (one.path / "sub" / "a.txt").is_file()
    assert wt.create(repo, data, "api nova").branch == "fnk/api-nova-2"  # pasta e branch
    git(repo, "branch", "fnk/api-nova-3")  # só a branch
    (one.path.parent / "api-nova-4").mkdir()  # só a pasta
    assert wt.create(repo, data, "api nova").branch == "fnk/api-nova-5"


def test_first_instances_created_at_the_same_time(repo, tmp_path):
    """Com a pasta de dados ainda por criar, uma delas falhava no Windows e ia trabalhar na pasta do usuário."""
    for turn in range(3):
        with ThreadPoolExecutor(4) as pool:
            trees = list(pool.map(lambda _: wt.create(repo, tmp_path / f"data{turn}", "api"), range(4)))
        assert sorted(tree.path.name for tree in trees) == ["api", "api-2", "api-3", "api-4"]
        for tree in trees:
            assert (tree.path / ".git").is_file() and "?" not in str(tree.path)
            assert wt.remove(tree) == wt.Removal(True, True)


def test_subfolder_is_kept_when_it_exists(repo, data):
    tree = wt.create(repo / "sub", data, "a")
    assert tree.cwd == tree.path / "sub"
    (repo / "fora-do-git").mkdir()
    tree = wt.create(repo / "fora-do-git", data, "b")
    assert tree.cwd == tree.path


def test_create_failures_have_a_reason(repo, data, tmp_path, monkeypatch):
    def reason(cwd, data_dir=data):
        with pytest.raises(wt.WorktreeError) as info:
            wt.create(cwd, data_dir, "x")
        return info.value.reason

    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    plain = tmp_path / "solta"
    plain.mkdir()
    assert reason(plain) == "not_repo"
    assert reason(init_repo(tmp_path / "vazio")) == "no_commit"
    assert reason(repo, None) == "no_data_dir"
    git(repo, "branch", "fnk")  # `fnk` impede criar `fnk/x`: o git recusa
    assert reason(repo) == "failed"
    monkeypatch.setattr(wt.shutil, "which", lambda _: None)
    assert reason(repo) == "no_git" and wt.current_branch(repo) == ""


def test_remove_only_without_work(repo, data):
    clean = wt.create(repo, data, "limpo")
    assert wt.remove(clean) == wt.Removal(True, True)
    assert not clean.path.exists() and not git(repo, "branch", "--list", "fnk/*")

    git(repo, "config", "status.showUntrackedFiles", "no")  # não pode esconder arquivo novo
    for name, file in (("novo", "novo.txt"), ("alterado", "sub/a.txt"), ("ignorado", ".env")):
        tree = wt.create(repo, data, name)
        (tree.path / file).write_text("trabalho", encoding="utf-8")
        assert wt.remove(tree) == wt.Removal(False, False), name
        assert (tree.path / file).read_text(encoding="utf-8") == "trabalho"
        assert wt._branch_exists(repo, tree.branch)


def test_remove_keeps_commits(repo, data):
    tree = wt.create(repo, data, "commits")
    git(tree.path, "commit", "-q", "--allow-empty", "-m", "novo")
    assert wt.remove(tree) == wt.Removal(True, False)
    assert git(repo, "log", "-1", "--format=%s", tree.branch) == "novo"

    detached = wt.create(repo, data, "solto")
    git(detached.path, "checkout", "-q", "--detach")
    git(detached.path, "commit", "-q", "--allow-empty", "-m", "sem branch")
    assert wt.remove(detached) == wt.Removal(False, False) and detached.path.is_dir()


# ---------- app ----------


async def test_instance_runs_in_its_worktree(repo, data):
    app = swarm(repo, data)
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n")
        await pilot.pause()
        assert app.screen.query_one("#workspace-select", Select).value is True
        await pilot.press(*"api", "enter")
        await settle(app, pilot)
        session, panel = app.active_session, app.active_panel()
        tree = session.worktree
        assert tree is not None and tree.branch == "fnk/api" and session.status is SessionStatus.IDLE
        assert panel.prompt_input.has_focus
        await panel.send("write")
        await settle(app, pilot)
        text = log_text(panel)
        assert f"Folder: {tree.path}" in text and "Branch: fnk/api" in text
        assert f"cwd={tree.path}" in text
        assert (tree.path / "novo.txt").is_file() and not (repo / "novo.txt").exists()

        await app.remove_session(session.id)  # sujo: fica, com aviso
        await settle(app, pilot)
        assert (tree.path / "novo.txt").is_file() and str(tree.path) in notices(app)


async def test_current_folder_chosen_with_keyboard(repo, data):
    app = swarm(repo, data)
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n")
        await pilot.pause()
        await pilot.press("tab", "tab")
        assert app.focused.id == "workspace-select"
        await pilot.press("enter", "down", "enter")
        await pilot.pause()
        assert app.focused.id == "instance-name"
        await pilot.press("enter")
        await settle(app, pilot)
        assert app.active_session.worktree is None and app.active_panel().cwd == repo
        assert "Branch: main" in log_text(app.active_panel())

        await pilot.press("escape", "N")
        await pilot.pause()
        await pilot.press("tab", *"oi", "tab", "tab", "enter", "down", "enter")
        await pilot.pause()
        assert app.focused.id == "initial-prompt"
        await pilot.press("enter")
        await settle(app, pilot)
        assert app.active_session.worktree is None
        assert f"cwd={repo}" in log_text(app.active_panel())
        assert not (data / "worktrees").exists() and not notices(app)


async def test_fallback_outside_repo_is_visible(data, tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    plain = tmp_path / "pasta [b]"  # colchetes não podem virar markup na notificação
    plain.mkdir()
    app = swarm(plain, data)
    async with app.run_test(size=WIDE) as pilot:
        session = await app.add_session(title="x [y]", prompt="oi")
        await settle(app, pilot)
        text = log_text(app.panel_for(session))
        assert session.worktree is None and session.status is SessionStatus.READY
        assert f"cwd={plain}" in text and "not a git repository" in text
        assert "x [y]" in notices(app) and "not a git repository" in notices(app)


async def test_spawn_uses_worktree_and_orchestrator_does_not(repo, data):
    app = swarm(repo, data)
    async with app.run_test(size=WIDE) as pilot:
        await app.start_orchestrator()
        spawn.enqueue(data, "da fila", "commit")
        (session,) = await app.drain_spawn_queue()
        await settle(app, pilot)
        tree = session.worktree
        assert tree.branch == "fnk/da-fila" and f"cwd={tree.path}" in log_text(app.panel_for(session))
        assert app.orchestrator.worktree is None and app.panel_for(app.orchestrator).cwd == repo
        await app.remove_session(session.id)
        await settle(app, pilot)
        assert not tree.path.exists()  # commitado: a pasta sai, a branch fica
        assert git(repo, "log", "-1", "--format=%s", tree.branch) == "novo"
        assert tree.branch in notices(app)


async def test_busy_until_ready_and_closed_meanwhile(repo, data):
    app = swarm(repo, data)
    async with app.run_test(size=WIDE) as pilot:
        session = await app.add_session(title="cedo")
        assert session.is_busy and not await app.panel_for(session).send("write")
        await app.remove_session(session.id)
        await settle(app, pilot)
        assert not git(repo, "branch", "--list", "fnk/*")
        assert len(git(repo, "worktree", "list").splitlines()) == 1


async def test_delete_stops_agent_before_removing_worktree(repo, data, monkeypatch):
    events = []
    from fnk_swarm.widgets import agent_panel

    stop, remove = agent_panel.AgentProcess.stop, wt.remove

    async def spy_stop(self, *args, **kwargs):
        await stop(self, *args, **kwargs)
        events.append(("stopped", self.running))

    def spy_remove(tree):
        events.append("remove")
        return remove(tree)

    monkeypatch.setattr(agent_panel.AgentProcess, "stop", spy_stop)
    monkeypatch.setattr(wt, "remove", spy_remove)
    app = swarm(repo, data)
    async with app.run_test(size=WIDE) as pilot:
        session = await app.add_session(title="lento", prompt="slow")
        panel = app.panel_for(session)
        for _ in range(100):
            await pilot.pause(0.05)
            if "cwd=" in log_text(panel):
                break
        assert session.is_busy
        await app.remove_session(session.id)
        for _ in range(100):
            await pilot.pause(0.05)
            if not session.worktree.path.exists():
                break
        assert events == [("stopped", False), "remove"]
        assert not session.worktree.path.exists()


@pytest.mark.parametrize("lang", ["en", "ja", "zh", "ko", "de", "fr"])
@pytest.mark.parametrize("size", [(130, 38), (90, 30), (64, 24), (44, 16)], ids=str)
@pytest.mark.parametrize("key", ["n", "N"])
async def test_option_is_visible_and_fits(lang, size, key):
    app = make_app(language=lang)
    async with app.run_test(size=size) as pilot:
        await pilot.press(key)
        await pilot.pause()
        dialog = app.screen.query_one(".dialog")
        assert dialog.max_scroll_y == 0
        for widget in dialog.query("Label, Input, PromptArea, Select, SelectCurrent"):
            assert widget.region.height >= 1 and widget.region.width > 0, widget
            assert dialog.region.contains_region(widget.region), widget
        screen = "\n".join("".join(s.text for s in strip) for strip in app.screen._compositor.render_strips())
        from fnk_swarm.core.i18n import t
        assert t("dialog.worktree", lang) in screen and t("dialog.workspace", lang) in screen


# ---------- merge ----------


def test_merge_brings_everything_once_and_without_commit(repo, tmp_path):
    tree = wt.create(repo, tmp_path / "data", "api")
    git(tree.path, "rm", "-q", "sub/a.txt")
    git(tree.path, "commit", "-qm", "apaga")
    (tree.path / "ação.txt").write_text("um\n", encoding="utf-8")
    (tree.path / "bin").write_bytes(b"\x00\xff\r\n\x80")
    (tree.path / ".env").write_text("SEGREDO", encoding="utf-8")
    (repo / "meu.txt").write_text("do usuário", encoding="utf-8")
    before = git(tree.path, "status", "--porcelain"), git(repo, "rev-parse", "HEAD")
    expected = ["A ação.txt", "A bin", "D sub/a.txt"]
    assert sorted(wt.changes(tree)) == expected
    assert sorted(wt.merge(tree)) == expected
    assert (repo / "ação.txt").read_text(encoding="utf-8") == "um\n"
    assert (repo / "bin").read_bytes() == b"\x00\xff\r\n\x80"
    assert not (repo / "sub" / "a.txt").exists() and not (repo / ".env").exists()
    assert (repo / "meu.txt").exists()
    assert before == (git(tree.path, "status", "--porcelain"), git(repo, "rev-parse", "HEAD"))
    # De novo: nada; depois de mais trabalho, só o que veio depois.
    assert wt.changes(tree) == wt.merge(tree) == []
    (tree.path / "ação.txt").write_text("um\ndois\n", encoding="utf-8")
    assert wt.merge(tree) == ["M ação.txt"]
    assert (repo / "ação.txt").read_text(encoding="utf-8") == "um\ndois\n"


def test_merge_conflict_changes_nothing(repo, tmp_path):
    tree = wt.create(repo, tmp_path / "data", "api")
    (tree.path / "novo.txt").write_text("x", encoding="utf-8")
    (tree.path / "sub" / "a.txt").write_text("instância", encoding="utf-8")
    (repo / "sub" / "a.txt").write_text("usuário", encoding="utf-8")
    with pytest.raises(wt.WorktreeError) as exc:
        wt.merge(tree)
    assert exc.value.reason == "conflict" and "a.txt" in exc.value.detail
    assert not (repo / "novo.txt").exists()
    assert (repo / "sub" / "a.txt").read_text(encoding="utf-8") == "usuário"
    assert len(wt.changes(tree)) == 2  # continua pendente


def test_merge_ignores_commits_that_the_checkout_already_has(repo, tmp_path):
    tree = wt.create(repo, tmp_path / "data", "api")
    (tree.path / "novo.txt").write_text("x", encoding="utf-8")
    git(tree.path, "add", ".")
    git(tree.path, "commit", "-qm", "novo")
    git(repo, "merge", "-q", tree.branch)
    assert wt.changes(tree) == []


def test_new_instance_does_not_inherit_the_merge_mark(repo, tmp_path):
    tree = wt.create(repo, tmp_path / "data", "api")
    (tree.path / "novo.txt").write_text("x", encoding="utf-8")
    wt.merge(tree)
    git(repo, "worktree", "remove", "--force", str(tree.path))
    git(repo, "branch", "-D", tree.branch)
    again = wt.create(repo, tmp_path / "data", "api")
    assert again.path == tree.path and wt.changes(again) == []
    (again.path / "novo.txt").write_text("x", encoding="utf-8")
    assert wt.changes(again) == ["A novo.txt"]
