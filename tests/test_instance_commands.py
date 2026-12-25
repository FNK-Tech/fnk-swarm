"""Instâncias numeradas e os comandos `fnk-swarm new` / `fnk-swarm delete`."""

from __future__ import annotations

import asyncio
import json

import pytest
from textual.widgets import Input

from fnk_swarm.app import FnkSwarmApp
from fnk_swarm.cli import main
from fnk_swarm.core import spawn
from fnk_swarm.core.config import AppConfig, Settings, load_config
from fnk_swarm.core.i18n import command_rules, LANGUAGES, default_orchestrator_prompt, t
from fnk_swarm.core.legacy_prompts import LEGACY_PROMPTS
from fnk_swarm.core.models import Session, SessionKind, SessionStatus
from fnk_swarm.core.paths import spawn_queue_dir
from fnk_swarm.core.prompts import with_rule
from fnk_swarm.widgets.agent_panel import AgentPanel
from fnk_swarm.widgets import FolderTabs, SettingsView
from fnk_swarm.widgets.sidebar import SessionItem

from .conftest import WIDE, log_text, make_app, make_config
from .test_orchestrator_rule import recorder, send  # noqa: F401  (fixture)
from .test_worktree import PWD, repo  # noqa: F401  (fixture)


def make_repo_app(tmp_path, cwd, **config) -> FnkSwarmApp:
    return FnkSwarmApp(settings=Settings(data_dir=tmp_path / "data"), config=make_config(**config),
                       agents=(PWD,), cwd=cwd)


def sidebar_labels(app) -> list[str]:
    items = app.query_one("#instances-list").children
    # Um item recém-montado ainda não tem o rótulo: só conta quem já o mostra.
    return [str(label.render()) for i in items if isinstance(i, SessionItem)
            for label in i.query(".session-title")]


def notifications(app) -> list[str]:
    return [n.message for n in app._notifications]


# ---------- numeração ----------


def test_label_keeps_the_real_number_visible():
    assert Session("instance 2", number=2).label == "instance 2"
    assert Session("auth-api", number=2).label == "2 · auth-api"
    assert Session("instance 2", number=1).label == "1 · instance 2"
    assert Session("Orchestrator", kind=SessionKind.ORCHESTRATOR).label == "Orchestrator"


async def test_numbers_are_stable_and_gap_is_filled_in_place():
    app = make_app(auto_start_orchestrator=True)
    async with app.run_test(size=WIDE) as pilot:
        for _ in range(3):
            await app.add_session()
        assert app.orchestrator.number is None
        assert sidebar_labels(app) == ["instance 1", "instance 2", "instance 3"]
        third = app.instance_by_number(3)
        await app.remove_session(app.instance_by_number(2).id)
        assert third.number == 3 and app.instance_by_number(2) is None
        assert sidebar_labels(app) == ["instance 1", "instance 3"]
        # `third` continua ativa e destacada, mesmo com itens entrando e saindo acima dela.
        assert app.active_session is third
        assert app.query_one("#instances-list").highlighted_child.session is third
        new = await app.add_session(title="auth-api", activate=False)
        assert new.number == 2 and sidebar_labels(app) == ["instance 1", "2 · auth-api", "instance 3"]
        assert app.query_one("#instances-list").highlighted_child.session is third
        # Atalhos e vizinha seguem a ordem visual.
        await pilot.press("ctrl+pageup")
        assert app.active_session is new
        await pilot.press("ctrl+pageup", "ctrl+pageup")
        assert app.active_session is app.orchestrator
        await pilot.press("ctrl+pagedown", "ctrl+pagedown", "ctrl+w", "enter")
        await pilot.pause()
        assert new.id not in app.sessions and app.active_session is third


async def test_simultaneous_creations_get_different_numbers():
    app = make_app()
    async with app.run_test(size=WIDE):
        await asyncio.gather(*(app.add_session() for _ in range(4)))
        assert [s.number for s in app.instances] == [1, 2, 3, 4]
        assert sidebar_labels(app) == [f"instance {n}" for n in range(1, 5)]


async def test_suggested_name_follows_the_real_number():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n")  # sugere "instance 1"
        await pilot.pause()
        await app.add_session(title="da fila", activate=False)
        await pilot.press("enter")
        await pilot.pause()
        assert sidebar_labels(app) == ["1 · da fila", "instance 2"]


@pytest.mark.parametrize("lang", ["en", "zh", "ja"])
@pytest.mark.parametrize("size", [(130, 38), (90, 30), (44, 16)])
async def test_number_is_visible_next_to_own_name(lang, size):
    app = make_app(language=lang)
    async with app.run_test(size=size) as pilot:
        session = await app.add_session(title="登录修复" * 12)
        await pilot.pause()

        def screen() -> str:
            return "\n".join("".join(s.text for s in strip) for strip in app.screen._compositor.render_strips())

        number = app.panel_for(session).query_one(".session-number")
        info = app.panel_for(session).query_one("#session-info")
        assert number.region.height == 1 and number.region.width >= 3
        assert info.region.height == 1 and info.region.x >= number.region.right
        assert app.panel_for(session).query_one("#mode-badge").region.right <= size[0]
        assert "1 · 登录" in screen().replace("\0", "")
        if not app.sidebar_visible:
            await pilot.press("ctrl+b")
            await pilot.pause()
        title = app.query_one(f"#item-{session.id} .session-title")
        assert title.region.height == 1 and title.region.width >= 8
        assert "▌ 1 · 登" in screen()
        # Com o nome padrão, o número não se repete; com o nome de outra, volta a aparecer.
        app.rename_session(session.id, "instance 1")
        await pilot.pause()
        assert not number.display and sidebar_labels(app) == ["instance 1"]
        app.rename_session(session.id, "instance 2")
        await pilot.pause()
        assert number.display and sidebar_labels(app) == ["1 · instance 2"]


# ---------- fila e linha de comando ----------


def run_cli(*argv: str) -> int:
    with pytest.raises(SystemExit) as exc:
        main(list(argv))
    return exc.value.code


def test_cli_queues_typed_requests_in_order(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FNK_SWARM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv(spawn.OWNER_ENV, "app-1")
    assert run_cli("new") == 0
    assert run_cli("delete", "3", "1", "3") == 0
    assert run_cli("new", "--name", "api\nv2", "--prompt", "faça ✓", "--agent", "claude", "--main") == 0
    assert run_cli("spawn", "--name", "x", "--prompt", "y") == 0
    assert "queued delete 3, 1" in capsys.readouterr().out
    assert spawn.drain(tmp_path, owner="app-1") == [
        spawn.SpawnRequest(), spawn.DeleteRequest((3, 1)),
        spawn.SpawnRequest("api v2", "faça ✓", "claude", worktree=False), spawn.SpawnRequest("x", "y"),
    ]


@pytest.mark.parametrize("argv", [
    ("delete",), ("delete", "0"), ("delete", "-1"), ("delete", "abc"), ("delete", "1", "2.5"),
    ("new", "--name", " "), ("new", "--prompt", ""), ("new", "--agent", ""), ("spawn", "--name", "", "--prompt", "x"),
])
def test_cli_rejects_bad_input(tmp_path, monkeypatch, capsys, argv):
    monkeypatch.setenv("FNK_SWARM_DATA_DIR", str(tmp_path))
    assert run_cli(*argv) == 2
    assert "fnk-swarm" in capsys.readouterr().err
    assert spawn.drain(tmp_path) == []


def test_invalid_json_is_discarded_and_old_json_accepted(tmp_path):
    queue = spawn_queue_dir(tmp_path)
    queue.mkdir(parents=True)
    bad = ["{oops", "[]", "null", '{"type": "quit"}', '{"type": []}', '{"type": "delete"}',
           '{"type": "delete", "numbers": []}', '{"type": "delete", "numbers": "1"}',
           '{"type": "delete", "numbers": [true]}', '{"type": "delete", "numbers": [1, 0]}',
           '{"type": "new", "name": 3}', '{"type": "new", "worktree": "no"}', '{"type": "new", "name": "\\ud800"}',
           '{"name": "sem prompt"}', "[" * 100_000]
    for i, text in enumerate(bad):
        (queue / f"{i:02d}.json").write_text(text, encoding="utf-8")
    old = {"name": "lint", "prompt": "rode", "agent": None, "created_at": 1.5}
    (queue / "99.json").write_text(json.dumps(old), encoding="utf-8")
    assert spawn.drain(tmp_path, limit=50) == [spawn.SpawnRequest("lint", "rode")]
    assert not list(queue.iterdir())


# ---------- no app ----------


async def test_new_with_and_without_prompt(tmp_path):
    app = make_app(tmp_path, auto_start_orchestrator=True)
    async with app.run_test(size=WIDE) as pilot:
        spawn.enqueue_new(tmp_path / "data")
        spawn.enqueue_new(tmp_path / "data", name="api", prompt="oi")
        idle, busy = await app.drain_spawn_queue()
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert sidebar_labels(app) == ["instance 1", "2 · api"]
        assert idle.status is SessionStatus.IDLE and idle.messages == []
        assert busy.status is SessionStatus.READY and busy.messages[0].content == "oi"
        assert app.active_session is app.orchestrator  # não rouba o foco


async def test_new_main_uses_current_folder(tmp_path, repo):  # noqa: F811
    app = make_repo_app(tmp_path, repo)
    async with app.run_test(size=WIDE) as pilot:
        spawn.enqueue_new(app.settings.data_dir, worktree=False)
        spawn.enqueue_new(app.settings.data_dir)
        here, isolated = await app.drain_spawn_queue()
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert here.worktree is None and app.panel_for(here).cwd == repo
        assert isolated.worktree is not None and app.panel_for(isolated).cwd != repo


async def test_delete_keeps_worktree_with_work(tmp_path, repo):  # noqa: F811
    app = make_repo_app(tmp_path, repo, auto_start_orchestrator=True)
    async with app.run_test(size=WIDE) as pilot:
        clean = await app.add_session()
        dirty = await app.add_session()
        await app.workers.wait_for_complete()
        (dirty.worktree.path / "novo.txt").write_text("x", encoding="utf-8")
        spawn.enqueue_delete(app.settings.data_dir, [1, 2], owner=app.app_id)
        await app.drain_spawn_queue()
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert app.instances == []
        assert not clean.worktree.path.exists() and (dirty.worktree.path / "novo.txt").exists()
        text = log_text(app.panel_for(app.orchestrator))
        assert "instance 1 deleted." in text and "instance 2: worktree kept" in text


async def test_delete_valid_missing_and_running(tmp_path):
    app = make_app(tmp_path, auto_start_orchestrator=True)
    async with app.run_test(size=WIDE) as pilot:
        await app.add_session(activate=False)
        running = await app.add_session(title="api [x]", prompt="slow", activate=False)
        await pilot.pause(0.3)
        assert running.is_busy
        spawn.enqueue_delete(tmp_path / "data", [2, 9], owner=app.app_id)
        await app.drain_spawn_queue()
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert sidebar_labels(app) == ["instance 1"] and not running.is_busy
        assert app.orchestrator is not None and app.active_session is app.orchestrator
        text = log_text(app.panel_for(app.orchestrator))
        for message in ("2 · api [x] deleted.", "There is no instance 9."):
            assert message in text and message in notifications(app)


async def test_new_and_delete_run_in_queue_order(tmp_path):
    app = make_app(tmp_path)
    data = tmp_path / "data"
    async with app.run_test(size=WIDE) as pilot:
        for name in ("a", "b"):
            spawn.enqueue_new(data, name=name)
        spawn.enqueue_delete(data, [1], owner=app.app_id)
        spawn.enqueue_new(data, name="c")  # ocupa o 1, que acabou de vagar
        spawn.enqueue_delete(data, [2], owner=app.app_id)
        # Duas voltas ao mesmo tempo: a segunda não passa na frente nem repete pedidos.
        await asyncio.gather(app.drain_spawn_queue(), app.drain_spawn_queue())
        await app.drain_spawn_queue()
        await pilot.pause()
        assert sidebar_labels(app) == ["1 · c"]


async def test_open_app_polls_the_queue(tmp_path):
    app = make_app(tmp_path, poll=True)
    async with app.run_test(size=WIDE) as pilot:
        spawn.enqueue_new(tmp_path / "data", name="a", prompt="slow")
        spawn.enqueue_new(tmp_path / "data", name="b")
        spawn.enqueue_delete(tmp_path / "data", [1], owner=app.app_id)
        for _ in range(100):
            await pilot.pause(0.1)
            if sidebar_labels(app) == ["2 · b"]:
                break
        assert sidebar_labels(app) == ["2 · b"] and [s.title for s in app.instances] == ["b"]


async def test_delete_from_queue_does_not_steal_focus(tmp_path):
    app = make_app(tmp_path)
    async with app.run_test(size=WIDE) as pilot:
        for _ in range(2):
            await app.add_session()
        app.query_one(FolderTabs).select("settings")
        await pilot.pause()
        field = app.query_one(SettingsView).query("TextArea").first()
        field.focus()
        await pilot.pause()
        spawn.enqueue_delete(tmp_path / "data", [2], owner=app.app_id)
        await app.drain_spawn_queue()
        await pilot.pause()
        assert app.focused is field
        # Com um diálogo aberto, apaga a última sem fechar nem quebrar o diálogo.
        app.query_one(FolderTabs).select("terminal")
        await pilot.pause()
        await pilot.press("escape", "n")
        await pilot.pause()
        spawn.enqueue_delete(tmp_path / "data", [1], owner=app.app_id)
        await app.drain_spawn_queue()
        await pilot.pause()
        assert app.instances == [] and isinstance(app.focused, Input)
        await pilot.press("enter")
        await pilot.pause()
        assert len(app.instances) == 1


# ---------- regra do Orquestrador ----------


async def test_rule_lists_instances_and_is_resent_only_when_list_changes(recorder):  # noqa: F811
    app = recorder.app("keeps", orchestrator_prompt="RULE")
    header = t("orchestrator.instances", "en")

    def rule(*rows: str) -> str:
        return f"RULE\n\n{command_rules('en', 'guided')}\n\n" + ("\n".join([header, *rows]) if rows else t("orchestrator.no_instances", "en"))

    async with app.run_test(size=WIDE) as pilot:
        orch = app.panel_for(app.orchestrator)
        await send(app, pilot, "um")
        session = await app.add_session(title="api", agent="plain", activate=False)
        await send(app, pilot, "dois")
        session.status = SessionStatus.ERROR  # status não entra na lista
        await send(app, pilot, "três")
        app.rename_session(session.id, "web")
        await send(app, pilot, "quatro")
        await app.remove_session(session.id)
        await send(app, pilot, "cinco", orch)
        assert recorder.inputs == [
            with_rule(rule(), "um"), with_rule(rule("- 1 · api (plain)"), "dois"), "três",
            with_rule(rule("- 1 · web (plain)"), "quatro"), with_rule(rule(), "cinco"),
        ]
        assert app.config.orchestrator_prompt == "RULE"


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize(("version", "expected"), [(1, "fnk-swarm spawn"), (2, "fnk-swarm new")])
def test_old_autonomous_prompt_migrates(tmp_path, lang, version, expected):
    path = tmp_path / "config.json"
    old = LEGACY_PROMPTS[lang]["autonomous"][version]
    assert expected in old
    raw = {**AppConfig(language=lang, orchestrator_mode="autonomous").to_dict(), "orchestrator_prompt": old}
    path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    assert load_config(path).orchestrator_prompt == default_orchestrator_prompt(lang, "autonomous")


async def test_focus_while_the_active_panel_is_leaving_does_not_crash(tmp_path):
    """Um foco já agendado pode rodar entre a saída do painel e a troca de `active_id`."""
    app = make_app(tmp_path)
    async with app.run_test(size=WIDE) as pilot:
        session = await app.add_session()
        await pilot.pause()
        await app.panel_for(session).remove()
        assert app.active_id == session.id and app.active_panel() is None
        app._focus_workspace()
        app.action_escape()


@pytest.mark.parametrize("queued", [True, False])
@pytest.mark.parametrize("gone", [True, False])
async def test_quit_in_the_middle_of_a_delete_does_not_crash(tmp_path, monkeypatch, gone, queued):
    """Sair enquanto o `delete` espera o painel sair não pode terminar em erro.

    `gone`: a tela já foi desmontada; senão, ela está lá, mas depois do `exit()` recusa widgets novos.
    """
    app = make_app(tmp_path, auto_start_orchestrator=True)
    async with app.run_test(size=WIDE) as pilot:
        for _ in range(2):
            session = await app.add_session()
        await pilot.pause()
        panel, remove = app.panel_for(app.instances[0]), AgentPanel.remove

        async def remove_while_leaving(self):
            await remove(self)
            if gone:
                await app.query("#body").remove()
            else:
                app.exit()

        monkeypatch.setattr(AgentPanel, "remove", remove_while_leaving)
        if queued:
            spawn.enqueue_delete(tmp_path / "data", [1, 2], owner=app.app_id)
            await app.drain_spawn_queue()
        else:
            await app._on_local_command(AgentPanel.LocalCommand("delete", "1 2"))
        assert not panel.is_attached and app.leaving and session.id in app.sessions
