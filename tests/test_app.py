from __future__ import annotations

import pytest

from fnk_swarm.app import FnkSwarmApp, layout_mode
from fnk_swarm.core import spawn
from fnk_swarm.core.i18n import t
from fnk_swarm.core.models import Role, SessionKind, SessionStatus
from fnk_swarm.widgets import AgentPanel, Banner, FolderTabs, NameScreen, SessionItem, Sidebar
from fnk_swarm.widgets.banner import SessionLogo
from fnk_swarm.widgets.dialogs import ConfirmScreen, HelpScreen, PromptScreen
from fnk_swarm.widgets.status_bar import format_key

from .conftest import WIDE, log_text, make_app, new_instance


async def settle(app: FnkSwarmApp, pilot) -> None:
    await pilot.pause()
    await app.workers.wait_for_complete()
    await pilot.pause()


def badge(panel: AgentPanel) -> str:
    return str(panel.query_one("#mode-badge").render())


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


@pytest.mark.parametrize("mode", ["guided", "autonomous"])
async def test_orchestrator_opens_idle_at_top_in_normal_mode(mode):
    app = make_app(auto_start_orchestrator=True, language="pt", orchestrator_mode=mode)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        orch = app.orchestrator
        assert orch is not None and orch.kind is SessionKind.ORCHESTRATOR
        assert orch.title == "Orquestrador" and orch.agent == "fake"
        # Nada roda ao abrir: sem mensagens, sem tarefa, sem linha de comando.
        assert orch.messages == [] and orch.runs == 0 and orch.status is SessionStatus.IDLE
        assert app.query_one("#orchestrator-list").display
        assert app.query_one("#orchestrator-badge").has_class("-active")
        panel = app.panel_for(orch)
        assert panel.transcript == [t("terminal.waiting", "pt", name="Orquestrador")]
        assert app.active_session is orch
        # Não entra sozinho no Input: atalhos de uma tecla funcionam logo de cara.
        assert not panel.prompt_input.has_focus and badge(panel) == "NORMAL"
        # O painel aparece de verdade: altura cheia e saída visível na tela.
        assert panel.region.height >= 20 and panel.output.region.height >= 10


async def test_escape_leaves_orchestrator_input_without_stopping_agent():
    app = make_app(auto_start_orchestrator=True)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        panel = app.panel_for(app.orchestrator)
        await pilot.press("i")  # INSERT
        await pilot.pause()
        assert panel.prompt_input.has_focus and badge(panel) == "INSERT"
        await pilot.press(*"slow analysis", "enter")
        for _ in range(60):
            await pilot.pause(0.05)
            if "fake: slow analysis" in log_text(panel):
                break
        assert app.orchestrator.status is SessionStatus.RUNNING
        await pilot.press("escape")  # sai do Input, o agente continua
        await pilot.pause()
        assert not panel.prompt_input.has_focus and badge(panel) == "NORMAL"
        assert app.focused is panel.output
        assert app.orchestrator.status is SessionStatus.RUNNING
        # Atalhos de uma tecla liberados: `n` abre o modal de nova instância.
        await pilot.press("n")
        await pilot.pause()
        assert isinstance(app.screen, NameScreen)
        await pilot.press("escape")  # cancela o modal
        await pilot.pause()
        await pilot.press("escape")  # agora sim: para o agente
        await settle(app, pilot)
        assert app.orchestrator.status is SessionStatus.READY
        assert "Agent stopped." in log_text(panel)
        await pilot.press("escape")
        assert app.focused is app.query_one("#orchestrator-list")


async def test_n_opens_name_modal_with_next_sequential_name():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n")
        await pilot.pause()
        assert isinstance(app.screen, NameScreen)
        field = app.screen.query_one("#instance-name")
        assert field.value == "instance 1" and field.selected_text == "instance 1"
        await pilot.press("enter")
        await pilot.pause()
        session = app.active_session
        assert session.title == "instance 1" and session.kind is SessionKind.INSTANCE
        # Recém-criada e nomeada: já entra no INSERT para digitar a tarefa.
        assert app.active_panel().prompt_input.has_focus
        await pilot.press("escape")
        await new_instance(pilot)
        assert [s.title for s in app.sessions.values()] == ["instance 1", "instance 2"]


async def test_n_with_custom_name():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot, "auth-api")
        session = app.active_session
        assert session.title == "auth-api"
        assert str(app.query_one(f"#item-{session.id} .session-title").render()) == "1 · auth-api"
        assert str(app.active_panel().query_one("#session-info").render()) == "auth-api  •  Agent: fake"


async def test_name_modal_escape_cancels():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("n")
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        assert app.sessions == {} and not isinstance(app.screen, NameScreen)


async def test_next_name_fills_gaps():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        for _ in range(3):
            await new_instance(pilot)
            await pilot.press("escape")
        await pilot.press("alt+up")  # instance 2
        await pilot.pause()
        assert app.active_session.title == "instance 2"
        await pilot.press("ctrl+w", "enter")
        await pilot.pause()
        assert app.next_instance_name() == "instance 2"


async def test_ctrl_n_creates_instance_even_inside_input():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot, "first")
        panel = app.active_panel()
        await pilot.press(*"half typed")
        assert panel.prompt_input.has_focus
        await pilot.press("ctrl+n")
        await pilot.pause()
        assert isinstance(app.screen, NameScreen)
        await pilot.press(*"second", "enter")
        await pilot.pause()
        assert [s.title for s in app.sessions.values()] == ["first", "second"]
        assert panel.prompt_input.text == "half typed"  # o texto do outro Input não se perde


async def test_r_renames_instance_keeping_agent_session():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        await pilot.press(*"oi", "enter")
        await settle(app, pilot)
        session = app.active_session
        agent_session, messages = session.agent_session, list(session.messages)
        await pilot.press("escape", "r")
        await pilot.pause()
        assert isinstance(app.screen, NameScreen)
        field = app.screen.query_one("#instance-name")
        assert field.value == "instance 1" and field.selected_text == "instance 1"
        await pilot.press(*"auth-api", "enter")
        await pilot.pause()
        assert session.title == "auth-api"
        assert session.agent_session == agent_session and session.messages == messages
        assert str(app.query_one(f"#item-{session.id} .session-title").render()) == "1 · auth-api"
        panel = app.active_panel()
        assert str(panel.query_one("#session-info").render()) == "auth-api  •  Agent: fake"
        assert "auth-api" in str(panel.prompt_input.placeholder)
        # A conversa continua: a próxima tarefa usa --resume com o mesmo agent_session.
        assert session.runs == 1


async def test_r_refuses_to_rename_orchestrator():
    app = make_app(auto_start_orchestrator=True)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        await pilot.press("r")
        await pilot.pause()
        assert not isinstance(app.screen, NameScreen)
        assert app.orchestrator.title == "Orchestrator"
        assert app.rename_session(app.orchestrator.id, "x") is None
        assert app.orchestrator.title == "Orchestrator"


async def test_sidebar_selection_keeps_normal_mode():
    app = make_app(auto_start_orchestrator=True)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        await new_instance(pilot, "worker")
        await pilot.press("escape", "escape")  # Input -> saída -> sidebar
        await pilot.pause()
        instances = app.query_one("#instances-list")
        assert app.focused is instances
        orch_list = app.query_one("#orchestrator-list")
        orch_list.focus()
        await pilot.press("enter")
        await pilot.pause()
        assert app.active_session is app.orchestrator
        assert app.focused is orch_list  # não pulou para o Input
        assert badge(app.active_panel()) == "NORMAL"
        await pilot.click(f"#item-{[s for s in app.sessions.values() if s.title == 'worker'][0].id}")
        await pilot.pause()
        assert app.active_session.title == "worker"
        assert not app.active_panel().prompt_input.has_focus


async def test_i_and_enter_enter_insert_mode():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        panel = app.active_panel()
        await pilot.press("escape")
        assert app.focused is panel.output and badge(panel) == "NORMAL"
        await pilot.press("enter")  # Enter na área do terminal
        assert panel.prompt_input.has_focus and badge(panel) == "INSERT"
        await pilot.press("escape", "escape")  # vai para a sidebar
        await pilot.press("i")
        assert panel.prompt_input.has_focus


async def test_typing_shortcut_letters_inside_input_types_them():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        await pilot.press("a", "r", "y", "q", "comma", "1", "i", "l")
        await pilot.pause()
        assert len(app.sessions) == 1
        assert app.focused.text == "aryq,1il"
        assert app.view == "terminal" and not isinstance(app.screen, NameScreen)


async def test_l_no_longer_switches_language():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("l")
        await pilot.pause()
        assert app.language == "en"
        assert all(b.key != "l" for b in app.BINDINGS)


async def test_shift_n_opens_prompt_dialog():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("N")
        await pilot.pause()
        assert isinstance(app.screen, PromptScreen)
        assert app.screen.focused.id == "agent-name"
        await pilot.press("enter")  # nome vazio: Enter só vai para o prompt
        assert app.screen.focused.id == "initial-prompt"
        await pilot.press("enter")  # prompt vazio não fecha
        assert isinstance(app.screen, PromptScreen)
        await pilot.press("n", *"ola", "enter")  # `n` é texto, não cria agente
        await settle(app, pilot)
        session = app.active_session
        assert session.title == "instance 1" and len(app.sessions) == 1
        assert session.messages[0].content == "nola"
        assert session.status is SessionStatus.READY


async def test_shift_n_with_custom_name_and_tab():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("N")
        await pilot.pause()
        await pilot.press(*"auth-api", "tab")
        assert app.screen.focused.id == "initial-prompt"
        await pilot.press(*"oi", "enter")
        await settle(app, pilot)
        session = app.active_session
        assert session.title == "auth-api" and session.messages[0].content == "oi"
        text = log_text(app.active_panel())
        assert text.index("auth-api is ready") < text.index("❯ oi")


async def test_a_no_longer_creates_agent():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("a")
        await pilot.pause()
        assert not isinstance(app.screen, NameScreen)
        assert all(b.key != "a" for b in app.BINDINGS)


async def test_logo_is_first_in_every_session_output():
    app = make_app(auto_start_orchestrator=True)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        await app.active_panel().send("oi")
        await settle(app, pilot)
        for _ in range(2):  # Orquestrador (ativo) e depois uma instância nova
            logo = app.active_panel().output.children[0]
            assert isinstance(logo, SessionLogo) and logo.region.height == 7  # FNK + assinatura
            await new_instance(pilot)
        # Orquestrador: logo antes do "pronto" e da primeira tarefa.
        orch = app.panel_for(app.orchestrator).output.children
        assert "is ready" in str(orch[1].render()) and str(orch[2].render()).startswith("❯ ")


async def test_logo_shrinks_in_narrow_panel():
    app = make_app()
    async with app.run_test(size=(28, 16)) as pilot:
        await new_instance(pilot)
        logo = app.active_panel().output.children[0]
        assert logo.region.height == 1 and "FNK SWARM" in str(logo.render())


async def test_d_deletes_instance_after_confirmation():
    app = make_app(auto_start_orchestrator=True)
    async with app.run_test(size=WIDE) as pilot:
        await settle(app, pilot)
        await new_instance(pilot)
        await pilot.press(*"slow", "enter", "escape")  # agente rodando
        await pilot.pause()
        doomed = app.active_session
        await new_instance(pilot)
        await pilot.press("escape", "alt+up")  # volta para instance 1 (RUNNING)
        await pilot.pause()
        assert app.active_session is doomed and doomed.is_busy
        await pilot.press("d")
        await pilot.pause()
        assert isinstance(app.screen, ConfirmScreen)
        await pilot.press("n")  # cancela
        await pilot.pause()
        assert doomed.id in app.sessions
        await pilot.press("d")
        await pilot.pause()
        await pilot.press("y")
        await settle(app, pilot)
        assert doomed.id not in app.sessions and not app.query(f"#item-{doomed.id}")
        assert not doomed.is_busy  # processo encerrado
        assert app.active_session.title == "instance 2"
        await pilot.press("d", "enter")  # Enter também confirma
        await pilot.pause()
        assert app.active_session is app.orchestrator  # volta para o Orquestrador
        await pilot.press("d")
        await pilot.pause()
        assert not isinstance(app.screen, ConfirmScreen) and app.orchestrator is not None


async def test_d_uses_highlighted_sidebar_item():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        await pilot.press("escape")
        await new_instance(pilot)
        await pilot.press("escape", "escape")  # foco na sidebar, instance 2 destacado
        assert app.sidebar.highlighted_session().title == "instance 2"
        await pilot.press("up")  # destaca instance 1 sem abrir
        await pilot.press("d", "y")
        await pilot.pause()
        assert [s.title for s in app.sessions.values()] == ["instance 2"]


async def test_runs_task_and_shows_output():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        session = app.active_session
        await pilot.press(*"oi swarm", "enter")
        await settle(app, pilot)
        assert [m.role for m in session.messages] == [Role.USER, Role.AGENT]
        assert "fake: oi swarm" in session.messages[1].content
        assert session.status is SessionStatus.READY
        assert app.query_one(f"#item-{session.id}", SessionItem).has_class("-ready")
        text = log_text(app.active_panel())
        assert text.index("❯ oi swarm") < text.index("fake: oi swarm") < text.index("✓ fake")


async def test_output_is_selectable_text_not_richlog():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        await pilot.press(*"oi", "enter")
        await settle(app, pilot)
        panel = app.active_panel()
        assert not panel.query("RichLog") and not panel.query("Log")
        response = panel.output.query_one(".response")
        assert response.allow_select and "fake: oi" in str(response.render())


async def test_copy_bar_and_number_keys_copy_prompt_blocks():
    app = make_app(language="pt")
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        await pilot.press(*"plan blocks", "enter")
        await settle(app, pilot)
        panel = app.active_panel()
        bar = panel.query_one(".copy-bar")
        assert bar.region.height == 1  # visível logo abaixo da resposta
        assert str(bar.query_one(".copy-label").render()) == "Copiar:"
        chips = list(bar.query(".copy-chip"))
        assert [str(c.render()) for c in chips] == ["[ Prompt 1 ]", "[ Prompt 2 ]"]
        await pilot.click(chips[1])
        await pilot.pause()
        assert app.clipboard == "Crie o schema do banco\ncom duas tabelas: users e sessions"
        await pilot.press("escape", "1")  # NORMAL + tecla 1
        await pilot.pause()
        assert app.clipboard == "Implemente o login com JWT ✓"
        await pilot.press("9")  # não existe: nada muda
        assert app.clipboard == "Implemente o login com JWT ✓"


async def test_y_copies_last_full_reply():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        await pilot.press("escape", "y")
        assert app.clipboard == ""  # nada ainda
        await pilot.press("i", *"first", "enter")
        await settle(app, pilot)
        await pilot.press(*"second", "enter")
        await settle(app, pilot)
        await pilot.press("escape", "y")
        assert app.clipboard == "fake: second\n◆ done 完了"


async def test_number_keys_only_copy_on_terminal_tab():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        await pilot.press(*"blocks", "enter")
        await settle(app, pilot)
        await pilot.press("escape", "tab")  # Diff
        await pilot.press("1")
        assert app.clipboard == ""


async def test_tab_cycles_terminal_diff_settings():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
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


async def test_help_dialog_is_translated_and_lists_new_shortcuts():
    app = make_app(language="de")
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("question_mark")
        await pilot.pause()
        assert isinstance(app.screen, HelpScreen)
        assert str(app.screen.query_one(".dialog-title").render()) == "TASTENKÜRZEL"
        body = str(app.screen.query_one("#help-body").render())
        for expected in ("Ctrl+N", "Instanz umbenennen", "Letzte Antwort kopieren", "1–9", "Esc"):
            assert expected in body
        assert "Sprache wechseln" not in body
        await pilot.press("n")
        assert app.sessions == {}
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, HelpScreen)


async def test_agent_failure_sets_error_status():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        await pilot.press(*"please fail", "enter")
        await settle(app, pilot)
        session = app.active_session
        assert session.status is SessionStatus.ERROR
        assert app.query_one(f"#item-{session.id}", SessionItem).has_class("-error")
        assert "code 3" in log_text(app.active_panel())


async def test_missing_agent_binary_is_reported():
    app = make_app(default_agent="ghost", language="pt")
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        await pilot.press(*"x", "enter")
        await settle(app, pilot)
        assert app.active_session.status is SessionStatus.ERROR
        assert t("terminal.not_found", "pt", agent="ghost") in log_text(app.active_panel())


async def test_close_last_session_returns_to_empty_state():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        await pilot.press("escape")
        await new_instance(pilot)
        await pilot.press("ctrl+w", "enter")
        await pilot.pause()
        await pilot.press("ctrl+w", "enter")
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


async def test_prompt_border_follows_accent_on_focus():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        prompt = app.active_panel().prompt_input
        assert prompt.has_focus and prompt.styles.border_left[1].hex == "#FF9900"
        await pilot.press("escape")
        await pilot.pause()
        assert prompt.styles.border_left[1].hex != "#FF9900"


async def test_copy_bar_shrinks_to_numbers_on_narrow_screens():
    app = make_app(language="ru")
    async with app.run_test(size=(44, 16)) as pilot:
        await new_instance(pilot)
        await pilot.press(*"blocks", "enter")
        await settle(app, pilot)
        bar = app.active_panel().query_one(".copy-bar")
        chips = list(bar.query(".copy-chip"))
        assert [str(c.render()) for c in chips] == ["[ 1 ]", "[ 2 ]"]
        assert all(c.region.right <= 44 for c in chips)
        await pilot.click(chips[1])
        assert app.clipboard.startswith("Crie o schema")
