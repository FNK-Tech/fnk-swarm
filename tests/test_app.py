from __future__ import annotations

import json

import pytest

from fnk_swarm.app import FnkSwarmApp, layout_mode
from fnk_swarm.core import spawn
from fnk_swarm.core.i18n import default_orchestrator_prompt, t
from fnk_swarm.core.models import Role, SessionKind, SessionStatus
from fnk_swarm.widgets import AgentPanel, Banner, FolderTabs, SessionItem, SettingsView, Sidebar
from fnk_swarm.widgets.dialogs import HelpScreen, PromptScreen
from fnk_swarm.widgets.status_bar import format_key

from .conftest import WIDE, log_text, make_app


async def settle(app: FnkSwarmApp, pilot) -> None:
    await pilot.pause()
    await app.workers.wait_for_complete()
    await pilot.pause()


async def test_starts_empty_without_orchestrator():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        assert app.sessions == {}
        assert app.query_one("#workspace").current == "empty"
        assert app.query_one(Banner).tier == "full"
        assert app.screen.has_class("-wide")
        assert app.query_one(FolderTabs).active == "terminal"
        assert not app.query_one("#orchestrator-list").display
        assert app.query_one("#instances-hint").display


async def test_orchestrator_auto_starts_at_top_with_prompt():
    app = make_app(auto_start_orchestrator=True, language="pt")
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        orch = app.orchestrator
        assert orch is not None and orch.kind is SessionKind.ORCHESTRATOR
        assert orch.title == "Orquestrador" and orch.agent == "fake"
        assert orch.messages[0].content == default_orchestrator_prompt("pt", "guided")
        assert orch.status is SessionStatus.READY
        assert app.query_one("#orchestrator-list").display
        assert app.query_one("#orchestrator-badge").has_class("-active")
        text = log_text(app.panel_for(orch))
        assert "fake: Olá, você é o orquestrador" in text
        assert "◆ done 完了" in text
        # O painel aparece de verdade: altura cheia e saída visível na tela.
        panel = app.panel_for(orch)
        assert panel.region.height >= 20 and panel.output.region.height >= 10


async def test_a_creates_instance_and_runs_task():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("a")
        await pilot.pause()
        session = app.active_session
        assert session.title == "agent-1" and session.kind is SessionKind.INSTANCE
        assert isinstance(app.focused.parent, AgentPanel)
        await pilot.press(*"oi swarm", "enter")
        await settle(app, pilot)
        assert [m.role for m in session.messages] == [Role.USER, Role.AGENT]
        assert "fake: oi swarm" in session.messages[1].content
        assert session.status is SessionStatus.READY
        assert app.query_one(f"#item-{session.id}", SessionItem).has_class("-ready")
        assert "✓ fake" in log_text(app.active_panel())


async def test_typing_a_inside_input_does_not_create_agent():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("a")
        await pilot.press("a", "l", "q", "comma")
        await pilot.pause()
        assert len(app.sessions) == 1
        assert app.focused.value == "alq,"
        assert app.language == "en" and app.view == "terminal"


async def test_shift_n_opens_prompt_dialog():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("N")
        await pilot.pause()
        assert isinstance(app.screen, PromptScreen)
        await pilot.press("a")  # vai para o input do diálogo, não cria agente
        await pilot.press(*"ola", "enter")
        await settle(app, pilot)
        session = app.active_session
        assert session.messages[0].content == "aola"
        assert session.status is SessionStatus.READY


async def test_tab_cycles_terminal_diff_settings():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("a")
        await pilot.pause()
        tabs = app.query_one(FolderTabs)
        workspace = app.query_one("#workspace")
        assert tabs.active == "terminal" and workspace.current == "terminal-view"
        await pilot.press("tab")
        assert tabs.active == "diff" and workspace.current == "diff-view"
        await pilot.press("tab")
        assert tabs.active == "settings" and workspace.current == "settings-view"
        await pilot.press("tab")
        assert tabs.active == "terminal" and workspace.current == "terminal-view"


async def test_comma_opens_settings_even_without_sessions():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("comma")
        await pilot.pause()
        assert app.view == "settings"
        assert app.query_one("#workspace").current == "settings-view"
        assert app.focused.id == "set-language"


async def test_l_cycles_language_persists_and_relabels(tmp_path):
    app = make_app(tmp_path, persist=True)
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        assert str(app.query_one("#instances-badge").render()) == "INSTANCES"
        await pilot.press("l")
        await pilot.pause()
        assert app.language == "pt"
        assert str(app.query_one("#instances-badge").render()) == "INSTÂNCIAS"
        saved = json.loads((tmp_path / "config" / "config.json").read_text(encoding="utf-8"))
        assert saved["language"] == "pt"
        assert saved["orchestrator_prompt"] == default_orchestrator_prompt("pt", "guided")
        for _ in range(5):
            await pilot.press("l")
        await pilot.pause()
        assert app.language == "zh"
        assert str(app.query_one("#instances-badge").render()) == "实例"
        assert app.query_one(FolderTabs).labels_for(120, "zh")["settings"] == "设置"


async def test_help_dialog_is_translated_and_modal_blocks_global_keys():
    app = make_app(language="de")
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("question_mark")
        await pilot.pause()
        assert isinstance(app.screen, HelpScreen)
        assert str(app.screen.query_one(".dialog-title").render()) == "TASTENKÜRZEL"
        await pilot.press("a")
        assert app.sessions == {}
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, HelpScreen)


async def test_agent_failure_sets_error_status():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("a", *"please fail", "enter")
        await settle(app, pilot)
        session = app.active_session
        assert session.status is SessionStatus.ERROR
        assert app.query_one(f"#item-{session.id}", SessionItem).has_class("-error")
        assert "code 3" in log_text(app.active_panel())


async def test_missing_agent_binary_is_reported():
    app = make_app(default_agent="ghost", language="pt")
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("a", *"x", "enter")
        await settle(app, pilot)
        assert app.active_session.status is SessionStatus.ERROR
        flat = " ".join(log_text(app.active_panel()).split())  # o RichLog quebra linhas longas
        assert t("terminal.not_found", "pt", agent="ghost") in flat


async def test_escape_stops_agent_then_returns_to_sidebar():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("a", *"slow task", "enter")
        for _ in range(50):
            await pilot.pause(0.05)
            if "fake: slow task" in log_text(app.active_panel()):
                break
        session = app.active_session
        assert session.status is SessionStatus.RUNNING
        await pilot.press("escape")
        await settle(app, pilot)
        assert session.status is SessionStatus.READY
        assert "Agent stopped." in log_text(app.active_panel())
        await pilot.press("escape")
        assert app.focused is app.query_one("#instances-list")


async def test_close_last_session_returns_to_empty_state():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("a")
        await pilot.press("escape", "a")
        await pilot.pause()
        await pilot.press("ctrl+w")
        await pilot.pause()
        await pilot.press("ctrl+w")
        await pilot.pause()
        assert app.sessions == {}
        assert app.query_one("#workspace").current == "empty"


async def test_spawn_queue_creates_instances(tmp_path):
    app = make_app(tmp_path, poll=True, auto_start_orchestrator=True, orchestrator_mode="autonomous")
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        orch = app.orchestrator
        assert app.panel_for(orch).autonomous
        spawn.enqueue(tmp_path / "data", "tests-runner", "rode os testes ✓", agent="fake")
        created = await app.drain_spawn_queue()
        await settle(app, pilot)
        assert [s.title for s in created] == ["tests-runner"]
        assert created[0].status is SessionStatus.READY
        assert "fake: rode os testes ✓" in created[0].messages[-1].content
        assert app.active_id == orch.id  # spawn não rouba o foco
        assert spawn.drain(tmp_path / "data") == []


@pytest.mark.parametrize(
    "size,mode",
    [((105, 30), "wide"), ((104, 30), "medium"), ((75, 30), "medium"), ((74, 30), "compact"),
     ((200, 19), "compact"), ((200, 20), "wide")],
)
def test_layout_mode_breakpoints(size, mode):
    assert layout_mode(*size) == mode


async def test_resize_switches_modes_live():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        sidebar = app.query_one(Sidebar)
        assert sidebar.display and app.screen.has_class("-wide")
        await pilot.resize_terminal(90, 30)
        await pilot.pause()
        assert app.screen.has_class("-medium") and sidebar.size.width <= 20
        await pilot.resize_terminal(60, 30)
        await pilot.pause()
        assert app.screen.has_class("-compact") and not sidebar.display
        assert app.query_one("#sidebar-hint").has_class("-visible")
        await pilot.press("ctrl+b")
        await pilot.pause()
        assert sidebar.display
        await pilot.resize_terminal(*WIDE)
        await pilot.pause()
        assert app.screen.has_class("-wide") and sidebar.display


async def test_ctrl_b_hides_sidebar_in_wide():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("ctrl+b")
        await pilot.pause()
        assert not app.query_one(Sidebar).display
        await pilot.press("ctrl+b")
        await pilot.pause()
        assert app.query_one(Sidebar).display


@pytest.mark.parametrize(
    "key,expected",
    [("ctrl+n", "Ctrl+N"), ("ctrl+pagedown,alt+down", "Ctrl+PgDn"), ("escape", "Esc"), ("N", "N"),
     ("?", "?"), ("comma", ","), (",", ",")],
)
def test_format_key(key, expected):
    assert format_key(key) == expected


async def test_session_header_shows_agent_and_mode():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("a")
        await pilot.pause()
        panel = app.active_panel()
        assert str(panel.query_one("#session-info").render()) == "agent-1  •  Agent: fake"
        badge = panel.query_one("#mode-badge")
        assert str(badge.render()) == "INSERT" and badge.has_class("-insert")
        await pilot.press("escape")
        await pilot.pause()
        assert str(badge.render()) == "NORMAL" and badge.has_class("-normal")


async def test_prompt_border_follows_accent_on_focus():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("a")
        await pilot.pause()
        prompt = app.active_panel().query_one("#prompt")
        assert prompt.has_focus and prompt.styles.border_left[1].hex == "#FF9900"
        await pilot.press("escape")
        await pilot.pause()
        assert prompt.styles.border_left[1].hex != "#FF9900"
