from __future__ import annotations

import pytest

from fnk_swarm.app import FnkSwarmApp, layout_mode
from fnk_swarm.core.config import Settings
from fnk_swarm.core.models import Role, SessionKind, SessionStatus
from fnk_swarm.core.providers import MockProvider
from fnk_swarm.widgets import Banner, ChatPanel, FolderTabs, MessageView, SessionItem, Sidebar
from fnk_swarm.widgets.dialogs import HelpScreen, PromptScreen
from fnk_swarm.widgets.status_bar import format_key

WIDE = (130, 40)


def make_app(delay: float = 0.0) -> FnkSwarmApp:
    return FnkSwarmApp(settings=Settings(mock_delay=delay), provider=MockProvider(delay=delay, seed=1))


def of_kind(app: FnkSwarmApp, kind: SessionKind):
    return [s for s in app.sessions.values() if s.kind is kind]


async def test_starts_in_empty_state():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        assert app.sessions == {}
        assert app.query_one("#workspace").current == "empty"
        assert app.query_one(Banner).tier == "full"
        assert app.theme == "fnk-dark"
        assert app.screen.has_class("-wide")
        assert app.query_one("#agents-hint").display and app.query_one("#chats-hint").display


async def test_n_creates_chat_and_streams():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n")
        await pilot.pause()
        assert len(of_kind(app, SessionKind.CHAT)) == 1
        panel = app.active_panel()
        assert app.query_one("#workspace").current == "chat-view"
        assert isinstance(app.focused.parent, ChatPanel)

        await pilot.press(*"oi swarm", "enter")
        await app.workers.wait_for_complete()
        await pilot.pause()
        roles = [m.role for m in panel.session.messages]
        assert roles == [Role.USER, Role.ASSISTANT]
        assert "oi swarm" in panel.session.messages[1].content
        assert panel.session.status is SessionStatus.READY
        assert len(panel.query(MessageView)) == 2
        assert app.query_one(f"#item-{panel.session.id}", SessionItem).has_class("-ready")


async def test_typing_n_inside_input_does_not_create_chat():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n")
        await pilot.press("n", "a", "q")
        await pilot.pause()
        assert len(app.sessions) == 1
        assert app.focused.value == "naq"


async def test_a_spins_up_agent_and_sections_highlight():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("a")
        await pilot.pause()
        agent = of_kind(app, SessionKind.AGENT)[0]
        assert agent.title == "agent-1"
        assert app.query_one("#agents-badge").has_class("-active")
        assert not app.query_one("#chats-badge").has_class("-active")


async def test_shift_n_opens_prompt_dialog():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("N")
        await pilot.pause()
        assert isinstance(app.screen, PromptScreen)
        await pilot.press("n")  # vai para o input do diálogo, não cria chat
        await pilot.press(*"ola", "enter")
        await pilot.pause()
        await app.workers.wait_for_complete()
        await pilot.pause()
        session = of_kind(app, SessionKind.CHAT)[0]
        assert session.messages[0].content == "nola"
        assert session.status is SessionStatus.READY


async def test_tab_cycles_folder_views():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("a")
        await pilot.pause()
        tabs = app.query_one(FolderTabs)
        workspace = app.query_one("#workspace")
        await pilot.press("tab")
        assert tabs.active == "diff" and workspace.current == "diff-view"
        await pilot.press("tab")
        assert tabs.active == "terminal" and workspace.current == "terminal-view"
        await pilot.press("tab")
        assert tabs.active == "chat" and workspace.current == "chat-view"


async def test_help_dialog_and_modal_blocks_global_keys():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("question_mark")
        await pilot.pause()
        assert isinstance(app.screen, HelpScreen)
        await pilot.press("n")
        assert app.sessions == {}
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, HelpScreen)


async def test_provider_error_sets_status():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n")
        await pilot.pause()
        app.focused.value = "/error"
        await pilot.press("enter")
        await app.workers.wait_for_complete()
        await pilot.pause()
        session = app.active_session
        assert session.status is SessionStatus.ERROR
        assert app.query_one(f"#item-{session.id}", SessionItem).has_class("-error")


async def test_escape_interrupts_then_returns_to_sidebar():
    app = make_app(delay=0.05)
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n")
        await pilot.press(*"longo", "enter")
        await pilot.pause(0.2)
        session = app.active_session
        assert session.status is SessionStatus.RUNNING
        await pilot.press("escape")
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert session.status is SessionStatus.READY
        assert session.messages[-1].content.endswith("*[interrupted]*")
        await pilot.press("escape")
        assert app.focused is app.query_one("#chats-list")


async def test_close_last_session_returns_to_empty_state():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n")
        await pilot.press("escape", "a")
        await pilot.pause()
        await pilot.press("ctrl+w")
        await pilot.pause()
        await pilot.press("ctrl+w")
        await pilot.pause()
        assert app.sessions == {}
        assert app.query_one("#workspace").current == "empty"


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
        assert not app.query_one("#sidebar-hint").has_class("-visible")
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
    "size,tier", [((130, 40), "full"), ((80, 24), "full"), ((80, 18), "compact"), ((60, 30), "full"), ((44, 30), "full"),
                  ((120, 12), "minimal"), ((30, 16), "minimal")],
)
async def test_banner_tiers_follow_size(size, tier):
    app = make_app()
    async with app.run_test(size=size) as pilot:
        await pilot.pause()
        banner = app.query_one(Banner)
        assert banner.tier == tier
        lines = banner.render().plain.splitlines()
        assert all(len(line.rstrip()) <= banner.size.width for line in lines)


@pytest.mark.parametrize(
    "key,expected",
    [("ctrl+n", "Ctrl+N"), ("ctrl+pagedown,alt+down", "Ctrl+PgDn"), ("escape", "Esc"), ("N", "N"), ("?", "?")],
)
def test_format_key(key, expected):
    assert format_key(key) == expected


async def test_session_header_shows_provider_and_mode():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n")
        await pilot.pause()
        panel = app.active_panel()
        info = str(panel.query_one("#session-info").render())
        assert "Chat 1  •  Provider: mock / mock-fast" in info and "press 'm'" in info
        badge = panel.query_one("#mode-badge")
        assert str(badge.render()) == "INSERT" and badge.has_class("-insert")
        await pilot.press("escape")
        await pilot.pause()
        assert str(badge.render()) == "NORMAL" and badge.has_class("-normal")


async def test_m_switches_model_outside_input_only():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n", "m")  # dentro do input: digita "m"
        await pilot.pause()
        session = app.active_session
        assert session.model == "" and app.focused.value == "m"
        await pilot.press("escape", "m")
        await pilot.pause()
        assert session.model == "mock-slow"
        assert "mock-slow" in str(app.active_panel().query_one("#session-info").render())
        await pilot.press("m")
        assert session.model == "mock-fast"


async def test_markdown_blocks_are_transparent_and_borders_follow_palette():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n", *"lista", "enter")
        await app.workers.wait_for_complete()
        await pilot.pause()
        panel = app.active_panel()
        for block in panel.query("MessageView.-assistant MarkdownParagraph, MessageView.-assistant MarkdownListItem"):
            assert block.styles.background.a == 0
        user = panel.query_one("MessageView.-user")
        assistant = panel.query_one("MessageView.-assistant")
        assert user.styles.border_left[1].hex == "#FFFFFF"
        assert assistant.styles.border_left[1].hex == "#FF9900"


async def test_prompt_border_turns_orange_on_focus():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n")
        await pilot.pause()
        prompt = app.active_panel().query_one("#prompt")
        assert prompt.has_focus and prompt.styles.border_left[1].hex == "#FF9900"
        await pilot.press("escape")
        await pilot.pause()
        assert prompt.styles.border_left[1].hex != "#FF9900"
