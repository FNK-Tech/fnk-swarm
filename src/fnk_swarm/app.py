"""FNK Swarm: aplicação Textual (MVP com provider mock)."""

from __future__ import annotations

import sys

from textual import events, on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import ContentSwitcher

from fnk_swarm.core.config import ConfigError, Settings, load_settings
from fnk_swarm.core.models import Session, SessionKind
from fnk_swarm.core.providers import Provider, create_provider
from fnk_swarm.styles import FNK_DARK, MAIN_CSS
from fnk_swarm.widgets import (
    Banner,
    ChatPanel,
    DiffView,
    FolderTabs,
    HelpScreen,
    PromptScreen,
    Sidebar,
    StatusBar,
    TerminalView,
)

# ---------- Breakpoints ----------

WIDE_MIN_WIDTH = 105
MEDIUM_MIN_WIDTH = 75
COMPACT_MAX_HEIGHT = 20  # height < 20 força compact
LAYOUT_MODES = ("wide", "medium", "compact")


def layout_mode(width: int, height: int) -> str:
    if width < MEDIUM_MIN_WIDTH or height < COMPACT_MAX_HEIGHT:
        return "compact"
    if width >= WIDE_MIN_WIDTH:
        return "wide"
    return "medium"


FOOTERS = {
    "wide": (
        (("n", "new chat"), ("a", "new agent"), ("N", "with prompt")),
        (("Tab", "switch view"), ("?", "help"), ("q", "quit")),
    ),
    "medium": (
        (("n", "chat"), ("a", "agent"), ("N", "prompt")),
        (("Tab", "view"), ("?", "help"), ("q", "quit")),
    ),
    "compact": ((("n", "chat"), ("a", "agent"), ("^b", "menu"), ("q", "quit")),),
}

# Ações bloqueadas enquanto um diálogo modal está aberto.
_GLOBAL_ACTIONS = frozenset(
    {"new_chat", "new_agent", "switch_model", "new_chat_prompt", "switch_view", "help", "quit",
     "toggle_sidebar", "close_session", "next_session", "prev_session", "escape"}
)


def panel_id(session_id: str) -> str:
    return f"panel-{session_id}"


class FnkSwarmApp(App[None]):
    TITLE = "FNK Swarm"
    CSS_PATH = str(MAIN_CSS)

    BINDINGS = [
        Binding("n", "new_chat", "New AI chat"),
        Binding("a", "new_agent", "Spin up an agent"),
        Binding("N", "new_chat_prompt", "New chat with a prompt", key_display="N"),
        Binding("m", "switch_model", "Switch model of the current session"),
        Binding("tab", "switch_view", "Switch view (Preview / Diff / Terminal)", priority=True),
        Binding("question_mark", "help", "Help", key_display="?"),
        Binding("q", "quit", "Quit"),
        Binding("ctrl+b", "toggle_sidebar", "Toggle sidebar", priority=True),
        Binding("ctrl+w", "close_session", "Close session", priority=True),
        Binding("ctrl+pagedown,alt+down", "next_session", "Next session", priority=True),
        Binding("ctrl+pageup,alt+up", "prev_session", "Previous session", priority=True),
        Binding("escape", "escape", "Stop reply / back to sidebar"),
        Binding("ctrl+q", "quit", "Quit (anywhere)", show=False),
    ]

    def __init__(self, settings: Settings | None = None, provider: Provider | None = None) -> None:
        super().__init__()
        self.settings = settings or Settings()
        self.provider = provider or create_provider(self.settings)
        self.sessions: dict[str, Session] = {}
        self.active_id: str | None = None
        self.view = "chat"
        self.layout_mode = "wide"
        self._counters = {SessionKind.CHAT: 0, SessionKind.AGENT: 0}
        # Registrado antes do CSS ser aplicado: o TCSS e o markup usam as variáveis do tema.
        self.register_theme(FNK_DARK)
        self.theme = FNK_DARK.name

    # ---------- composição ----------

    def compose(self) -> ComposeResult:
        with Horizontal(id="body"):
            yield Sidebar(id="sidebar")
            with Vertical(id="main"):
                yield FolderTabs(id="folder-tabs")
                with ContentSwitcher(id="workspace", initial="empty"):
                    yield Banner(id="empty")
                    yield ContentSwitcher(id="chat-view")
                    yield DiffView(id="diff-view")
                    yield TerminalView(id="terminal-view")
        yield StatusBar(FOOTERS, id="statusbar")

    def on_mount(self) -> None:
        self._apply_layout_mode(self.size.width, self.size.height)
        self.sidebar.focus_session(None)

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

    def active_panel(self) -> ChatPanel | None:
        if not self.active_id:
            return None
        return self.query_one(f"#{panel_id(self.active_id)}", ChatPanel)

    # ---------- sessões ----------

    async def add_session(self, kind: SessionKind) -> Session:
        self._counters[kind] += 1
        n = self._counters[kind]
        title = f"agent-{n}" if kind is SessionKind.AGENT else f"Chat {n}"
        session = Session(title=title, kind=kind, provider=self.provider.name)
        self.sessions[session.id] = session
        await self.query_one("#chat-view", ContentSwitcher).mount(ChatPanel(session, self.provider))
        await self.sidebar.add_session(session)
        self.activate(session.id)
        return session

    def activate(self, session_id: str | None) -> None:
        self.active_id = session_id
        self.sidebar.set_active(session_id)
        self._sync_workspace()
        self._refresh_chrome()
        self.call_after_refresh(self._focus_workspace)

    def _sync_workspace(self) -> None:
        workspace = self.query_one("#workspace", ContentSwitcher)
        session = self.active_session
        if session is None:
            workspace.current = "empty"
            return
        if self.view == "chat":
            self.query_one("#chat-view", ContentSwitcher).current = panel_id(session.id)
            workspace.current = "chat-view"
        elif self.view == "diff":
            self.query_one(DiffView).show(session)
            workspace.current = "diff-view"
        else:
            self.query_one(TerminalView).show(session)
            workspace.current = "terminal-view"

    def _focus_workspace(self) -> None:
        panel = self.active_panel()
        if panel and self.view == "chat":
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
        self.activate(event.session_id)

    @on(FolderTabs.Changed)
    def _on_view_changed(self, event: FolderTabs.Changed) -> None:
        self.view = event.view
        self._sync_workspace()
        if self.view == "chat":
            self._focus_workspace()

    @on(ChatPanel.StatusChanged)
    def _on_status_changed(self, event: ChatPanel.StatusChanged) -> None:
        self.sidebar.update_session(event.session)
        if event.session.id == self.active_id and self.view != "chat":
            self._sync_workspace()

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if isinstance(self.screen, ModalScreen) and action in _GLOBAL_ACTIONS:
            return False
        return True

    # ---------- ações ----------

    async def action_new_chat(self) -> None:
        await self.add_session(SessionKind.CHAT)

    async def action_new_agent(self) -> None:
        await self.add_session(SessionKind.AGENT)

    def action_new_chat_prompt(self) -> None:
        self.push_screen(PromptScreen(), self._start_chat_with_prompt)

    async def _start_chat_with_prompt(self, prompt: str | None) -> None:
        if not prompt:
            return
        session = await self.add_session(SessionKind.CHAT)
        await self.query_one(f"#{panel_id(session.id)}", ChatPanel).send(prompt)

    def action_switch_model(self) -> None:
        panel = self.active_panel()
        if panel is None:
            self.notify("Open a chat or agent first (n / a).")
            return
        model = panel.switch_model()
        self.notify(f"{panel.session.title}: model {model} (next reply)")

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
            panel.cancel_stream()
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
        if panel and panel.cancel_stream():
            self.notify("Reply interrupted.")
            return
        if self.sidebar_visible:
            self.sidebar.focus_session(self.active_session)
        else:
            self.set_focus(None)


def main() -> None:
    """Ponto de entrada do comando `fnk-swarm` (Linux, Windows e macOS)."""
    try:
        settings = load_settings()
        app = FnkSwarmApp(settings=settings)
    except ConfigError as exc:
        print(f"fnk-swarm: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
    app.run()


if __name__ == "__main__":
    main()
