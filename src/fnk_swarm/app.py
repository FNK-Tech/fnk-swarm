"""FNK Swarm: TUI para orquestrar agentes CLI de terminal (Orquestrador + instâncias)."""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from textual import events, on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import ContentSwitcher

from fnk_swarm.core import spawn
from fnk_swarm.core.agents import KNOWN_AGENTS, AgentSpec, detect_agents, find_executable, spec_for
from fnk_swarm.core.config import AppConfig, ConfigError, Settings, load_config, load_settings, save_config
from fnk_swarm.core.i18n import LANGUAGE_LABELS, next_language, t
from fnk_swarm.core.models import Session, SessionKind
from fnk_swarm.styles import MAIN_CSS
from fnk_swarm.styles.theme import make_theme, secondary_for
from fnk_swarm.widgets import (
    AgentPanel,
    Banner,
    DiffView,
    FolderTabs,
    HelpScreen,
    PromptScreen,
    SettingsView,
    Sidebar,
    StatusBar,
)

# ---------- Breakpoints ----------

WIDE_MIN_WIDTH = 105
MEDIUM_MIN_WIDTH = 75
COMPACT_MAX_HEIGHT = 20  # height < 20 força compact
LAYOUT_MODES = ("wide", "medium", "compact")
SPAWN_POLL_SECONDS = 1.0


def layout_mode(width: int, height: int) -> str:
    if width < MEDIUM_MIN_WIDTH or height < COMPACT_MAX_HEIGHT:
        return "compact"
    if width >= WIDE_MIN_WIDTH:
        return "wide"
    return "medium"


# (tecla exibida, chave i18n da descrição)
FOOTERS = {
    "wide": (
        (("a", "footer.new_agent"), ("N", "footer.with_prompt"), (",", "footer.settings"),
         ("l", "footer.language")),
        (("Tab", "footer.switch_tab"), ("?", "footer.help"), ("q", "footer.quit")),
    ),
    "medium": (
        (("a", "footer.agent"), ("N", "footer.prompt"), (",", "footer.settings")),
        (("Tab", "footer.tab"), ("?", "footer.help"), ("q", "footer.quit")),
    ),
    "compact": ((("a", "footer.agent"), (",", "footer.settings"), ("^b", "footer.menu"),
                 ("q", "footer.quit")),),
}

# Ações bloqueadas enquanto um diálogo modal está aberto.
_GLOBAL_ACTIONS = frozenset(
    {"new_agent", "new_agent_prompt", "open_settings", "cycle_language", "switch_view", "help",
     "quit", "toggle_sidebar", "close_session", "next_session", "prev_session", "escape"}
)
_ACCENT_LINES = re.compile(r"^\$(primary|secondary): #[0-9A-Fa-f]{6};", re.M)


def panel_id(session_id: str) -> str:
    return f"panel-{session_id}"


class FnkSwarmApp(App[None]):
    TITLE = "FNK Swarm"
    CSS_PATH = str(MAIN_CSS)

    # A descrição de cada Binding é a chave i18n mostrada na ajuda (?).
    BINDINGS = [
        Binding("a", "new_agent", "help.new_agent"),
        Binding("N", "new_agent_prompt", "help.new_agent_prompt", key_display="N"),
        Binding("comma", "open_settings", "help.settings", key_display=","),
        Binding("l", "cycle_language", "help.language"),
        Binding("tab", "switch_view", "help.switch_view", priority=True),
        Binding("question_mark", "help", "help.help", key_display="?"),
        Binding("q", "quit", "help.quit"),
        Binding("ctrl+b", "toggle_sidebar", "help.toggle_sidebar", priority=True),
        Binding("ctrl+w", "close_session", "help.close_session", priority=True),
        Binding("ctrl+pagedown,alt+down", "next_session", "help.next_session", priority=True),
        Binding("ctrl+pageup,alt+up", "prev_session", "help.prev_session", priority=True),
        Binding("escape", "escape", "help.escape"),
        Binding("ctrl+q", "quit", "help.quit_anywhere", show=False),
    ]

    def __init__(
        self,
        settings: Settings | None = None,
        config: AppConfig | None = None,
        *,
        persist: bool = False,
        agents: Sequence[AgentSpec] = KNOWN_AGENTS,
        poll_spawn: bool = False,
        cwd: Path | None = None,
    ) -> None:
        super().__init__()
        self.settings = settings or Settings()
        self.persist = persist and self.settings.config_path is not None
        self.config = config or load_config(self.settings.config_path if persist else None)
        self.agent_specs = tuple(agents)
        self.poll_spawn = poll_spawn and self.settings.data_dir is not None
        self.cwd = cwd
        self.sessions: dict[str, Session] = {}
        self.active_id: str | None = None
        self.view = "terminal"
        self.layout_mode = "wide"
        self._instance_counter = 0
        self._applied_accent = ""
        # Registrado antes do CSS ser aplicado: o markup de Content usa as variáveis do tema.
        self._register_accent_theme(self.config.accent)

    # ---------- idioma e acento ----------

    @property
    def language(self) -> str:
        return self.config.language

    @property
    def accent(self) -> str:
        return self.config.accent

    def _register_accent_theme(self, accent: str) -> None:
        name = f"fnk-{accent.lstrip('#').lower()}"
        self.register_theme(make_theme(accent, name=name))
        self.theme = name

    def apply_accent(self, accent: str) -> None:
        """Troca a cor de acento ao vivo: tema (markup) + variáveis do topo do main.tcss."""
        if accent == self._applied_accent:
            return
        self._applied_accent = accent
        self._register_accent_theme(accent)
        css = MAIN_CSS.read_text(encoding="utf-8")
        values = {"primary": accent, "secondary": secondary_for(accent)}
        css = _ACCENT_LINES.sub(lambda m: f"${m.group(1)}: {values[m.group(1)]};", css)
        key = next((k for k in self.stylesheet.source if Path(k[0]) == MAIN_CSS), (str(MAIN_CSS), ""))
        self.stylesheet.add_source(css, read_from=key)
        self.refresh_css(animate=False)
        for widget in self.query("Banner, FolderTabs"):
            widget.refresh()

    def relabel(self) -> None:
        """Reaplica todos os textos no idioma atual, sem perder sessões em andamento."""
        self.sidebar.relabel()
        self.query_one(StatusBar).relabel()
        self.query_one(FolderTabs).refresh()
        self.query_one(Banner).refresh()
        self.query_one(SettingsView).relabel()
        for panel in self.query(AgentPanel):
            panel.relabel()
        self._sync_workspace()

    def update_config(self, config: AppConfig) -> None:
        old = self.config
        self.config = config
        if self.persist and self.settings.config_path:
            save_config(config, self.settings.config_path)
        self.apply_accent(config.accent)
        if config.language != old.language:
            self.relabel()
        autonomous = config.orchestrator_mode == "autonomous"
        for panel in self.query(AgentPanel):
            panel.autonomous = autonomous and panel.session.kind is SessionKind.ORCHESTRATOR

    # ---------- composição ----------

    def compose(self) -> ComposeResult:
        detected = [a.spec.name for a in detect_agents(self.agent_specs) if a.available]
        with Horizontal(id="body"):
            yield Sidebar(id="sidebar")
            with Vertical(id="main"):
                yield FolderTabs(id="folder-tabs")
                with ContentSwitcher(id="workspace", initial="empty"):
                    yield Banner(id="empty")
                    yield ContentSwitcher(id="terminal-view")
                    yield DiffView(id="diff-view")
                    yield SettingsView(
                        self.config, [s.name for s in self.agent_specs], detected, id="settings-view"
                    )
        yield StatusBar(FOOTERS, id="statusbar")

    async def on_mount(self) -> None:
        self.apply_accent(self.config.accent)
        self._apply_layout_mode(self.size.width, self.size.height)
        self.sidebar.focus_session(None)
        if self.config.auto_start_orchestrator:
            await self.start_orchestrator()
        if self.poll_spawn:
            self.set_interval(SPAWN_POLL_SECONDS, self.drain_spawn_queue)

    # ---------- responsividade ----------

    def on_resize(self, event: events.Resize) -> None:
        self._apply_layout_mode(event.size.width, event.size.height)

    def _apply_layout_mode(self, width: int, height: int) -> None:
        mode = layout_mode(width, height)
        self.layout_mode = mode
        main_screen = self.screen_stack[0] if self.screen_stack else self.screen
        for name in LAYOUT_MODES:
            main_screen.set_class(name == mode, f"-{name}")
        if not self.sidebar_visible and self.focused and self.sidebar in self.focused.ancestors:
            self._focus_workspace()
        self._refresh_chrome()
        self.query_one(Banner).refresh()

    @property
    def sidebar_visible(self) -> bool:
        sidebar = self.sidebar
        if self.layout_mode == "compact":
            return sidebar.has_class("-shown")
        return not sidebar.has_class("-hidden")

    # ---------- atalhos de consulta ----------

    @property
    def sidebar(self) -> Sidebar:
        return self.query_one(Sidebar)

    @property
    def active_session(self) -> Session | None:
        return self.sessions.get(self.active_id) if self.active_id else None

    def active_panel(self) -> AgentPanel | None:
        if not self.active_id:
            return None
        return self.query_one(f"#{panel_id(self.active_id)}", AgentPanel)

    def panel_for(self, session: Session) -> AgentPanel:
        return self.query_one(f"#{panel_id(session.id)}", AgentPanel)

    @property
    def orchestrator(self) -> Session | None:
        return next((s for s in self.sessions.values() if s.kind is SessionKind.ORCHESTRATOR), None)

    # ---------- sessões ----------

    def agent_env(self) -> dict[str, str]:
        """Ambiente extra dos agentes: o `fnk-swarm spawn` do filho cai na mesma fila."""
        env: dict[str, str] = {}
        if self.settings.data_dir is not None:
            env["FNK_SWARM_DATA_DIR"] = str(self.settings.data_dir)
        return env

    async def add_session(
        self,
        kind: SessionKind = SessionKind.INSTANCE,
        *,
        agent: str | None = None,
        title: str | None = None,
        prompt: str | None = None,
        activate: bool = True,
    ) -> Session:
        agent = agent or self.config.default_agent
        if title is None:
            self._instance_counter += 1
            title = f"agent-{self._instance_counter}"
        session = Session(title=title, agent=agent, kind=kind)
        self.sessions[session.id] = session
        autonomous = kind is SessionKind.ORCHESTRATOR and self.config.orchestrator_mode == "autonomous"
        panel = AgentPanel(session, spec_for(agent, self.agent_specs), cwd=self.cwd, env=self.agent_env(),
                           autonomous=autonomous)
        await self.query_one("#terminal-view", ContentSwitcher).mount(panel)
        await self.sidebar.add_session(session)
        if activate or self.active_id is None:
            self.activate(session.id)
        if prompt:
            await panel.send(prompt)
        return session

    async def start_orchestrator(self) -> Session:
        """Cria (ou reaproveita) a sessão Orchestrator no topo e envia o prompt configurado."""
        if self.orchestrator is not None:
            return self.orchestrator
        return await self.add_session(
            SessionKind.ORCHESTRATOR,
            agent=self.config.default_agent,
            title=t("orchestrator.title", self.language),
            prompt=self.config.orchestrator_prompt,
        )

    async def drain_spawn_queue(self) -> list[Session]:
        """Cria as instâncias pedidas por `fnk-swarm spawn` (modo autônomo)."""
        if self.settings.data_dir is None:
            return []
        created = []
        for request in spawn.drain(self.settings.data_dir):
            created.append(await self.add_session(
                SessionKind.INSTANCE, agent=request.agent, title=request.name, prompt=request.prompt,
                activate=False,
            ))
        return created

    def activate(self, session_id: str | None) -> None:
        self.active_id = session_id
        self.sidebar.set_active(session_id)
        self._sync_workspace()
        self._refresh_chrome()
        self.call_after_refresh(self._focus_workspace)

    def _sync_workspace(self) -> None:
        workspace = self.query_one("#workspace", ContentSwitcher)
        if self.view == "settings":
            workspace.current = "settings-view"
            return
        session = self.active_session
        if session is None:
            workspace.current = "empty"
            return
        if self.view == "terminal":
            self.query_one("#terminal-view", ContentSwitcher).current = panel_id(session.id)
            workspace.current = "terminal-view"
        else:
            self.query_one(DiffView).show(session)
            workspace.current = "diff-view"

    def _focus_workspace(self) -> None:
        panel = self.active_panel()
        if self.view == "settings":
            self.query_one(SettingsView).focus_first()
        elif panel and self.view == "terminal":
            panel.focus_input()
        elif self.sidebar_visible:
            self.sidebar.focus_session(self.active_session)
        else:
            self.set_focus(None)

    def _refresh_chrome(self) -> None:
        compact_hidden = self.layout_mode == "compact" and not self.sidebar_visible
        self.query_one(StatusBar).set_sidebar_hint(compact_hidden, len(self.sessions))

    # ---------- eventos ----------

    @on(Sidebar.SessionSelected)
    def _on_session_selected(self, event: Sidebar.SessionSelected) -> None:
        if self.view == "settings":
            self.query_one(FolderTabs).select("terminal")
        self.activate(event.session_id)

    @on(FolderTabs.Changed)
    def _on_view_changed(self, event: FolderTabs.Changed) -> None:
        self.view = event.view
        self._sync_workspace()
        if self.view in ("terminal", "settings"):
            self._focus_workspace()

    @on(AgentPanel.StatusChanged)
    def _on_status_changed(self, event: AgentPanel.StatusChanged) -> None:
        self.sidebar.update_session(event.session)
        if event.session.id == self.active_id and self.view == "diff":
            self._sync_workspace()

    @on(SettingsView.Saved)
    def _on_settings_saved(self, event: SettingsView.Saved) -> None:
        self.update_config(event.config)
        self.notify(t("notify.saved", self.language))

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if isinstance(self.screen, ModalScreen) and action in _GLOBAL_ACTIONS:
            return False
        return True

    # ---------- ações ----------

    async def action_new_agent(self) -> None:
        if self.view == "settings":
            self.query_one(FolderTabs).select("terminal")
        await self.add_session(SessionKind.INSTANCE)

    def action_new_agent_prompt(self) -> None:
        self.push_screen(PromptScreen(), self._start_agent_with_prompt)

    async def _start_agent_with_prompt(self, prompt: str | None) -> None:
        if not prompt:
            return
        if self.view == "settings":
            self.query_one(FolderTabs).select("terminal")
        await self.add_session(SessionKind.INSTANCE, prompt=prompt)

    def action_open_settings(self) -> None:
        self.query_one(FolderTabs).select("settings")

    def action_cycle_language(self) -> None:
        self.update_config(self.config.with_changes(language=next_language(self.language)))
        self.query_one(SettingsView).load(self.config)
        self.notify(t("notify.language", self.language, language=LANGUAGE_LABELS[self.language]))

    def action_switch_view(self) -> None:
        self.query_one(FolderTabs).cycle(1)

    def action_help(self) -> None:
        self.push_screen(HelpScreen(self.BINDINGS))

    def action_toggle_sidebar(self) -> None:
        sidebar = self.sidebar
        sidebar.toggle_class("-shown" if self.layout_mode == "compact" else "-hidden")
        if self.sidebar_visible:
            self.sidebar.focus_session(self.active_session)
        elif self.focused and sidebar in self.focused.ancestors:
            self._focus_workspace()
        self._refresh_chrome()

    async def action_close_session(self) -> None:
        session = self.active_session
        if session is None:
            return
        ids = list(self.sessions)
        index = ids.index(session.id)
        panel = self.active_panel()
        if panel:
            panel.cancel_run()
            await panel.remove()
        del self.sessions[session.id]
        await self.sidebar.remove_session(session.id)
        remaining = list(self.sessions)
        self.activate(remaining[min(index, len(remaining) - 1)] if remaining else None)

    def _cycle_session(self, step: int) -> None:
        ids = list(self.sessions)
        if not ids:
            return
        current = ids.index(self.active_id) if self.active_id in ids else -step
        self.activate(ids[(current + step) % len(ids)])

    def action_next_session(self) -> None:
        self._cycle_session(1)

    def action_prev_session(self) -> None:
        self._cycle_session(-1)

    def action_escape(self) -> None:
        panel = self.active_panel()
        if panel and panel.cancel_run():
            self.notify(t("terminal.stopped", self.language))
            return
        if self.sidebar_visible:
            self.sidebar.focus_session(self.active_session)
        else:
            self.set_focus(None)


# ---------- linha de comando ----------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fnk-swarm", description="FNK Swarm: terminal agent orchestrator")
    sub = parser.add_subparsers(dest="command")
    sp = sub.add_parser("spawn", help="queue a new agent instance in the running FNK Swarm")
    sp.add_argument("--name", required=True, help="instance name shown in the sidebar")
    sp.add_argument("--prompt", required=True, help="task sent to the agent")
    sp.add_argument("--agent", default=None, help="agent CLI (default: the one in Settings)")
    return parser


def run_spawn(name: str, prompt: str, agent: str | None) -> int:
    settings = load_settings()
    if settings.data_dir is None:  # pragma: no cover - load_settings sempre resolve
        raise ConfigError("diretório de dados indefinido")
    if agent and find_executable(agent) is None and agent not in {s.name for s in KNOWN_AGENTS}:
        print(f"fnk-swarm: warning: agent {agent!r} not found in PATH", file=sys.stderr)
    path = spawn.enqueue(settings.data_dir, name, prompt, agent)
    print(f"queued {name!r} -> {path.name}")
    return 0


def main(argv: Sequence[str] | None = None) -> None:
    """Ponto de entrada do comando `fnk-swarm` (Linux, Windows e macOS)."""
    args = build_parser().parse_args(argv)
    try:
        if args.command == "spawn":
            try:
                raise SystemExit(run_spawn(args.name, args.prompt, args.agent))
            except ValueError as exc:
                print(f"fnk-swarm: {exc}", file=sys.stderr)
                raise SystemExit(2) from exc
        settings = load_settings()
        app = FnkSwarmApp(settings=settings, persist=True, poll_spawn=True, cwd=Path.cwd())
    except ConfigError as exc:
        print(f"fnk-swarm: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
    app.run()


if __name__ == "__main__":
    main()
