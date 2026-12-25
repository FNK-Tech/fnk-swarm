"""FNK Swarm: TUI para orquestrar agentes CLI de terminal (Orquestrador + instâncias)."""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import subprocess
import sys
import time
from collections import Counter, deque
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from itertools import count
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

from textual import events, on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.css.query import NoMatches
from textual.screen import ModalScreen
from textual.widget import MountError
from textual.widgets import ContentSwitcher, Input, Label, TextArea
from textual.worker import Worker, WorkerState

from fnk_swarm.core import background, results, spawn, update, worktree as git_worktree
from fnk_swarm import __version__
from fnk_swarm.core.agents import (
    KNOWN_AGENTS,
    AgentSpec,
    detect_agents,
    find_executable,
    first_available_agent,
    spec_for,
)
from fnk_swarm.core.config import AppConfig, ConfigError, Settings, load_config, load_settings, save_config
from fnk_swarm.core.i18n import command_rules, t
from fnk_swarm.core.limits import RESUME_GRACE, clock
from fnk_swarm.core.models import Message, Role, Session, SessionKind, SessionStatus, instance_name
from fnk_swarm.core.ponytail import PONYTAIL_RULE
from fnk_swarm.core.prompts import SendBlock, extract_sends
from fnk_swarm.core.shared import Seed, SharedContext, instruction_excludes, project_brief
from fnk_swarm.styles import MAIN_CSS
from fnk_swarm.styles.theme import make_theme, secondary_for
from fnk_swarm.widgets import (
    AgentPanel,
    Banner,
    ConfirmScreen,
    DiffView,
    FolderTabs,
    HelpScreen,
    NameScreen,
    PromptScreen,
    SettingsView,
    Sidebar,
    StatusBar,
)

if TYPE_CHECKING:
    from fnk_swarm.background_host import Host

# ---------- Breakpoints ----------

WIDE_MIN_WIDTH = 105
MEDIUM_MIN_WIDTH = 75
COMPACT_MAX_HEIGHT = 20  # height < 20 força compact
LAYOUT_MODES = ("wide", "medium", "compact")
SPAWN_POLL_SECONDS = 1.0
RESUME_CHECK_SECONDS = 15.0  # relógio, não cronômetro: o computador pode dormir no meio
MAX_SENDS_PER_REPLY = 10  # envio automático: o que passar disso numa resposta vira aviso


def layout_mode(width: int, height: int) -> str:
    if width < MEDIUM_MIN_WIDTH or height < COMPACT_MAX_HEIGHT:
        return "compact"
    if width >= WIDE_MIN_WIDTH:
        return "wide"
    return "medium"


# (tecla exibida, chave i18n da descrição)
FOOTERS = {
    "wide": (
        (("n", "footer.new_agent"), ("N", "footer.with_prompt"), ("r", "footer.rename"),
         ("d", "footer.delete"), ("y", "footer.copy"), (",", "footer.settings")),
        (("Tab", "footer.switch_tab"), ("?", "footer.help"), ("q", "footer.quit")),
    ),
    "medium": (
        (("n", "footer.agent"), ("r", "footer.rename"), ("d", "footer.delete"), ("y", "footer.copy"),
         (",", "footer.settings")),
        (("Tab", "footer.tab"), ("?", "footer.help"), ("q", "footer.quit")),
    ),
    "compact": ((("n", "footer.agent"), (",", "footer.settings"), ("^b", "footer.menu"),
                 ("q", "footer.quit")),),
}

# Ações bloqueadas enquanto um diálogo modal está aberto.
_GLOBAL_ACTIONS = frozenset(
    {"new_agent", "new_agent_prompt", "open_settings", "switch_view", "help", "quit",
     "toggle_sidebar", "close_session", "next_session", "prev_session", "escape", "rename",
     "copy_reply", "copy_prompt", "insert", "delete_agent"}
)
_ACCENT_LINES = re.compile(r"^\$(primary|secondary): #[0-9A-Fa-f]{6};", re.M)


def turn_reply(session: Session) -> Message | None:
    """Resposta à última mensagem enviada; None se não houve ou se a vez ainda não começou.

    É a que vem logo depois da mensagem: as vezes que o agente começa sozinho ficam antes dela ou
    no fim da lista, e por isso nunca são confundidas com a resposta.
    """
    messages = session.messages
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].role is Role.USER:
            return messages[i + 1] if i + 1 < len(messages) else None
    return None


def panel_id(session_id: str) -> str:
    return f"panel-{session_id}"


class FnkSwarmApp(App[None]):
    TITLE = "FNK Swarm"
    CSS_PATH = str(MAIN_CSS)

    # A descrição de cada Binding é a chave i18n mostrada na ajuda (?). Teclas de uma letra só
    # chegam aqui fora de campos de texto (modo NORMAL); Ctrl+N tem prioridade em qualquer lugar.
    BINDINGS = [
        Binding("n", "new_agent", "help.new_agent"),
        Binding("ctrl+n", "new_agent", "help.new_agent_anywhere", priority=True),
        Binding("N", "new_agent_prompt", "help.new_agent_prompt", key_display="N"),
        Binding("i", "insert", "help.insert"),
        Binding("r", "rename", "help.rename"),
        Binding("d", "delete_agent", "help.delete_agent"),
        Binding("y", "copy_reply", "help.copy_reply"),
        Binding("1", "copy_prompt(1)", "help.copy_prompt", key_display="1–9"),
        *(Binding(str(n), f"copy_prompt({n})", "", show=False) for n in range(2, 10)),
        Binding("comma", "open_settings", "help.settings", key_display=","),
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
        check_updates: bool = False,
    ) -> None:
        super().__init__()
        self.settings = settings or Settings()
        self.persist = persist and self.settings.config_path is not None
        self.config = config or self._initial_config()
        self.agent_specs = tuple(agents)
        self.poll_spawn = poll_spawn and self.settings.data_dir is not None
        self.cwd = cwd
        self.check_updates = check_updates  # só o `main()` liga: testes nunca consultam a rede
        self.update_ready = False
        # Só no processo de fundo: sair da tela é desconectar o terminal, não encerrar o app.
        self.host: Host | None = None
        self.sessions: dict[str, Session] = {}  # na ordem da sidebar
        self.app_id = uuid4().hex  # desta execução: separa os pedidos de cada app na fila única
        self._drain_lock = asyncio.Lock()
        self.shared = SharedContext(self._on_seed)
        self._shared_cost = results.Spent("shared context", {}, 0.0)
        self._closed_cost = results.Spent("deleted instances", {}, 0.0)
        # Envio automático do modo guiado: mensagens à espera de cada instância (id -> textos).
        self._outbox: dict[str, deque[str]] = {}
        self._ended: dict[str, Message] = {}  # id -> última resposta cujo fim já foi tratado
        self._stopped: dict[str, Message | None] = {}  # id -> resposta interrompida com Esc
        self.active_id: str | None = None
        self.view = "terminal"
        self.layout_mode = "wide"
        self._applied_accent = ""
        self.agents_missing = False  # nenhum CLI conhecido no PATH: o banner mostra como instalar
        # Registrado antes do CSS ser aplicado: o markup de Content usa as variáveis do tema.
        self._register_accent_theme(self.config.accent)

    def _initial_config(self) -> AppConfig:
        """config.json salvo; na primeira execução (sem arquivo), o primeiro agente instalado
        (ordem de FIRST_RUN_AGENTS) vira o padrão e a config é gravada."""
        path = self.settings.config_path if self.persist else None
        if path is None or path.is_file():
            return load_config(path)
        config = AppConfig()
        found = first_available_agent()
        if found:
            config = config.with_changes(default_agent=found)
            save_config(config, path)
        return config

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
        for widget in self.query("Banner, FolderTabs, SessionLogo"):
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
        if old.sends_automatically and not config.sends_automatically:
            for session in self.instances:
                self._discard_outbox(session, "guided.reason_disabled")
        autonomous = config.orchestrator_mode == "autonomous"
        for panel in self.query(AgentPanel):
            panel.recolor()
            panel.autonomous = autonomous and panel.session.kind is SessionKind.ORCHESTRATOR
        # O Orquestrador usa sempre o agente padrão; as instâncias ficam com o agente delas.
        if self.orchestrator is not None:
            panel = self.panel_for(self.orchestrator)
            panel.set_agent(spec_for(config.default_agent, self.agent_specs))
            self._set_options(self.orchestrator, panel)

    # ---------- composição ----------

    def compose(self) -> ComposeResult:
        detected = [a.spec.name for a in detect_agents(self.agent_specs) if a.available]
        # Nenhum CLI conhecido e o default_agent também não está no PATH.
        self.agents_missing = not detected and find_executable(self.config.default_agent) is None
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
        polls = self.poll_spawn and self.settings.data_dir is not None
        if polls:  # antes das sessões, que guardam arquivos nesta pasta
            with suppress(OSError):  # sem a pasta, só o `fnk-swarm result` deixa de funcionar
                results.open_board(self.settings.data_dir, self.app_id)
        if self.config.auto_start_orchestrator and not self.agents_missing:
            await self.start_orchestrator()
        if polls:
            self.set_interval(SPAWN_POLL_SECONDS, self.drain_spawn_queue)
        self.set_interval(RESUME_CHECK_SECONDS, self.resume_due)
        self._start_update_check()

    async def on_unmount(self) -> None:
        await self.shared.close()
        if self.poll_spawn and self.settings.data_dir is not None:
            results.close_board(self.settings.data_dir, self.app_id)

    def _start_update_check(self) -> None:
        if self.check_updates and self.config.check_updates and not self.update_ready:
            self.run_worker(self.check_for_update(), group="update", exclusive=True, exit_on_error=False)

    async def check_for_update(self, **kwargs) -> bool:
        """Consulta o repositório numa thread (não trava a UI); avisa uma vez se houver commit novo."""
        if not await asyncio.to_thread(update.update_available, self.settings.data_dir, **kwargs):
            return False
        self.update_ready = True
        self.query_one(StatusBar).show_update()
        self.notify(t("notify.update_available", self.language), timeout=15)
        return True

    # ---------- segundo plano ----------

    @property
    def worth_keeping(self) -> bool:
        """Há o que manter vivo sem terminal? Um Orquestrador nunca usado não conta."""
        return any(s.kind is SessionKind.INSTANCE or s.messages for s in self.sessions.values())

    def on_reattach(self) -> None:
        """Um terminal voltou: ele não tem nada na tela, então tudo é redesenhado."""
        self.refresh(layout=True)
        self._start_update_check()

    async def action_quit(self) -> None:
        if self.host is not None:
            self.host.detach()
        else:
            await super().action_quit()

    async def action_help_quit(self) -> None:
        """`Ctrl+C` sem nada selecionado para copiar."""
        if self.host is not None:
            self.host.detach()  # nada se perde: não precisa perguntar
        else:
            super().action_help_quit()

    # ---------- responsividade ----------

    def on_resize(self, event: events.Resize) -> None:
        if not self.leaving:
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
    def leaving(self) -> bool:
        """O app está saindo: depois de um `await`, confira antes de mexer nos widgets.

        A partir do `exit()` (que define `return_code`), montar qualquer coisa levanta MountError; com o
        app parado, os widgets somem um a um, e a sidebar perde os filhos antes de sair.
        """
        return self.return_code is not None or not self.is_running or not self.query(Sidebar)

    @contextmanager
    def _until_leaving(self) -> Iterator[None]:
        """Para mexer nos widgets em vários passos: se o app começa a sair no meio, para ali, sem erro."""
        try:
            yield
        except (NoMatches, MountError):
            if not self.leaving:
                raise

    @property
    def sidebar(self) -> Sidebar:
        return self.query_one(Sidebar)

    @property
    def active_session(self) -> Session | None:
        return self.sessions.get(self.active_id) if self.active_id else None

    def active_panel(self) -> AgentPanel | None:
        if not self.active_id:
            return None
        # Ao fechar a sessão, o painel sai antes de `active_id` mudar: nesse intervalo não há painel.
        return next(iter(self.query(f"#{panel_id(self.active_id)}").results(AgentPanel)), None)

    def panel_for(self, session: Session) -> AgentPanel:
        return self.query_one(f"#{panel_id(session.id)}", AgentPanel)

    @property
    def orchestrator(self) -> Session | None:
        return next((s for s in self.sessions.values() if s.kind is SessionKind.ORCHESTRATOR), None)

    @property
    def instances(self) -> list[Session]:
        """Instâncias por número, sem o Orquestrador."""
        return [s for s in self.sessions.values() if s.kind is SessionKind.INSTANCE]

    def instance_by_number(self, number: int) -> Session | None:
        return next((s for s in self.instances if s.number == number), None)

    # ---------- sessões ----------

    def agent_options(self) -> list[tuple[str, str]]:
        """(rótulo, nome) dos agentes para os modais; os fora do PATH vêm marcados."""
        names = dict.fromkeys([*(s.name for s in self.agent_specs), self.config.default_agent])
        missing = t("settings.not_found", self.language)
        return [
            (name if find_executable(spec_for(name, self.agent_specs).command) else f"{name} ({missing})", name)
            for name in names
        ]

    def agent_env(self) -> dict[str, str]:
        """Ambiente extra dos agentes: o `fnk-swarm new`/`delete`/`spawn` do filho cai na mesma fila,
        em nome deste app."""
        env = {spawn.OWNER_ENV: self.app_id}
        if self.settings.data_dir is not None:
            env["FNK_SWARM_DATA_DIR"] = str(self.settings.data_dir)
        return env

    def token_saver_rule(self, agent: str) -> str:
        """Regra de economia, no idioma atual, se `agent` está marcado nas Settings; senão, vazio."""
        return t("token_saver.rule", self.language) if agent in self.config.token_saver_agents else ""

    def ponytail_rule(self, agent: str) -> str:
        return PONYTAIL_RULE if agent in self.config.ponytail_agents else ""

    def orchestrator_rule(self) -> str:
        """Regra da config + instâncias atuais. Sem nada volátil (status...): mudou, é reenviada."""
        rows = [f"- {s.number} · {s.title} ({s.agent_label})" for s in self.instances]
        listing = ("\n".join([t("orchestrator.instances", self.language), *rows]) if rows
                   else t("orchestrator.no_instances", self.language))
        parts = [self.config.orchestrator_prompt, command_rules(self.language, self.config.orchestrator_mode),
                 listing]
        session = self.orchestrator
        if session is not None and self.cwd is not None and self._is_lean(session, self.panel_for(session).spec):
            if brief := project_brief(self.cwd):
                parts.append(t("orchestrator.brief", self.language, brief=brief))
        if self.config.sends_automatically:  # por último: prevalece sobre a instrução dos blocos ```text
            parts.append(t("orchestrator.auto_send", self.language))
        return "\n\n".join(parts)

    async def add_session(
        self,
        kind: SessionKind = SessionKind.INSTANCE,
        *,
        agent: str | None = None,
        title: str | None = None,
        prompt: str | None = None,
        activate: bool = True,
        focus_input: bool = False,
        worktree: bool = True,
        model: str | None = None,
        mcp: tuple[str, ...] | None = None,
    ) -> Session:
        """Cria a sessão e a mostra na hora.

        `worktree` (só instâncias): trabalha num git worktree próprio, em vez da pasta atual. O git
        roda em segundo plano; até terminar, a sessão fica ocupada e `prompt` espera.
        """
        agent = agent or self.config.default_agent
        number = self.next_instance_number() if kind is SessionKind.INSTANCE else None
        session = Session(title=title or instance_name(number or 0), agent=agent, kind=kind, number=number,
                          model=model, mcp=mcp)
        prepare = self.cwd is not None and kind is SessionKind.INSTANCE
        if prepare:
            session.status = SessionStatus.RUNNING  # `send` recusa tarefas até a pasta existir
        # Sem `await` desde a escolha do número: duas criações seguidas não pegam o mesmo.
        self.sessions[session.id] = session
        self.sessions = dict(sorted(self.sessions.items(), key=lambda item: item[1].number or 0))
        orchestrator = kind is SessionKind.ORCHESTRATOR
        autonomous = orchestrator and self.config.orchestrator_mode == "autonomous"
        panel = AgentPanel(session, spec_for(agent, self.agent_specs), cwd=self.cwd, env=self.agent_env(),
                           autonomous=autonomous,
                           rule=self.orchestrator_rule if orchestrator else None,
                           saver=self.token_saver_rule,
                           ponytail=None if orchestrator else self.ponytail_rule,
                           seed=lambda spec: self._seed_for(session, spec),
                           forget_seed=self.shared.forget)
        self._set_options(session, panel)
        with self._until_leaving():
            await self.query_one("#terminal-view", ContentSwitcher).mount(panel)
            if number is not None:
                await panel.header.mount(Label(f"{number} ·", classes="session-number"), before="#session-info")
                self._show_number(session)
            await self.sidebar.add_session(session)
            if activate or self.active_id is None:
                self.activate(session.id, focus_input=focus_input)
        if self.leaving:  # nem o git nem o agente começam
            return session
        if prepare:
            self.run_worker(self._prepare_workspace(session, panel, worktree, prompt), group="worktree")
        elif prompt:
            await panel.send(prompt)
        self._publish(session)
        return session

    def _is_lean(self, session: Session, spec: AgentSpec) -> bool:
        return (self.config.lean_orchestrator and session.kind is SessionKind.ORCHESTRATOR
                and bool(spec.lean_args))

    @staticmethod
    def _model_args(session: Session, spec: AgentSpec) -> tuple[str, ...]:
        return tuple(a.replace("{model}", session.model) for a in spec.model_args) if session.model else ()

    async def _seed_for(self, session: Session, spec: AgentSpec) -> Seed | None:
        """Semente do contexto comum, ou None (desligado, CLI sem bifurcação, falha)."""
        if (not self.config.share_context or not spec.fork_args or self.cwd is None
                or self._is_lean(session, spec)):
            return None
        model = self._model_args(session, spec)
        return await self.shared.get(lambda seed: spec.argv("", session=seed, options=model), self.cwd,
                                     self.agent_env(), session.model or "")

    def _set_options(self, session: Session, panel: AgentPanel) -> None:
        """Argumentos próprios da sessão: modelo, servidores MCP e o que não repetir da semente."""
        spec, tree = panel.spec, session.worktree
        args = self._model_args(session, spec)
        settings: dict[str, object] = {}
        excludes: list[str] = []
        if self._is_lean(session, spec):
            args += spec.lean_args
            if self.cwd is not None:
                settings["claudeMdExcludes"] = instruction_excludes(self.cwd, self.cwd)
        elif session.mcp is not None and spec.no_mcp_args:
            if session.mcp:
                settings["allowedMcpServers"] = [{"serverName": name} for name in session.mcp]
            else:
                args += spec.no_mcp_args
        if tree is not None and self.config.share_context and spec.fork_args:
            excludes = instruction_excludes(tree.repo, tree.path)
        panel.options = args + self._settings_args(session.id, settings)
        # Só quem partiu da semente já conhece as instruções do projeto.
        panel.fork_options = (args + self._settings_args(f"{session.id}-fork", {**settings, "claudeMdExcludes": excludes})
                              if excludes else panel.options)

    def _settings_args(self, name: str, settings: Mapping[str, object]) -> tuple[str, ...]:
        if not settings or self.settings.data_dir is None:
            return ()
        try:
            return "--settings", str(results.settings_file(self.settings.data_dir, self.app_id, name, settings))
        except OSError:
            return ()

    def _show_number(self, session: Session) -> None:
        """Número no cabeçalho do terminal, quando o título não o mostra."""
        for label in self.panel_for(session).query(".session-number"):
            label.display = session.shows_number

    async def _prepare_workspace(self, session: Session, panel: AgentPanel, worktree: bool,
                                 prompt: str | None) -> None:
        """Define a pasta da instância (worktree, ou a atual se não der), mostra-a e envia `prompt`."""
        assert self.cwd is not None
        failure = ""
        tree = None
        if worktree:
            panel._note(t("worktree.preparing", self.language))
            try:
                tree = await asyncio.to_thread(
                    git_worktree.create, self.cwd, self.settings.data_dir, session.title)
            except (git_worktree.WorktreeError, OSError) as exc:
                if isinstance(exc, git_worktree.WorktreeError):
                    reason = exc.detail or t(f"worktree.{exc.reason}", self.language)
                else:
                    reason = str(exc)
                failure = t("worktree.fallback", self.language, name=session.label, reason=reason)
        branch = tree.branch if tree else await asyncio.to_thread(git_worktree.current_branch, self.cwd)
        session.worktree = tree
        if session.id not in self.sessions:  # fechada enquanto o git rodava
            await self._discard_worktree(session, [])
            return
        if self.leaving:  # o worktree fica no disco, como o das outras instâncias abertas
            return
        if failure:
            panel._error(failure)
            self.notify(failure, severity="warning", markup=False)
        if tree:
            panel.cwd = tree.cwd
            self._set_options(session, panel)
        panel._note(t("worktree.folder", self.language, path=panel.cwd))
        if branch:
            panel._note(t("worktree.branch", self.language, branch=branch))
        session.status = SessionStatus.IDLE
        self.sidebar.update_session(session)
        if prompt:
            await panel.send(prompt)
        else:
            await self._pump_outbox(session)
        self._publish(session)

    async def _discard_worktree(self, session: Session, runs: Sequence[Worker],
                                by_command: bool = False) -> None:
        """Depois que o agente parou, apaga o worktree sem trabalho; o que ficar é avisado."""
        tree = session.worktree
        if tree is None:
            return
        while not all(run.is_finished for run in runs):  # o worker só termina com o processo morto
            await asyncio.sleep(0.05)
        if any(run.state is WorkerState.ERROR for run in runs):
            result = git_worktree.Removal(False, False)  # sem garantia de que o processo parou
        else:
            result = await asyncio.to_thread(git_worktree.remove, tree)
        if result.path_removed and result.branch_removed:
            return
        key = "worktree.branch_kept" if result.path_removed else "worktree.kept"
        text = t(key, self.language, name=session.label, path=tree.path, branch=tree.branch)
        self.notify(text, timeout=15, markup=False)
        if by_command:
            self._note_orchestrator(text)

    def _note_orchestrator(self, text: str) -> None:
        if self.orchestrator is not None and not self.leaving:
            self.panel_for(self.orchestrator)._note(text)

    # ---------- resultados (`fnk-swarm result`) ----------

    def _publish(self, session: Session) -> None:
        """Grava o estado da instância para os comandos que o Orquestrador roda."""
        data_dir = self.settings.data_dir
        if data_dir is None or not self.poll_spawn or session.id not in self.sessions:
            return
        waiting = not self._is_free(session) or bool(self._outbox.get(session.id))
        result, tree = session.result, session.worktree
        with suppress(OSError):  # disco cheio ou arquivo preso: o agente segue
            results.publish(data_dir, self.app_id, results.Record(
                session.number or 0, session.title, session.agent,
                "limit" if session.status is SessionStatus.PAUSED else "running" if waiting
                else result.status if result else "idle",
                session.runs, result.text if result else "", dict(result.usage) if result else {},
                result.resets_at if result else None, dict(session.usage), session.cost,
                {k: str(getattr(tree, k)) for k in ("path", "branch", "base", "repo")} if tree else None))

    def _reply(self, request_id: str, text: str, *, ok: bool = True) -> None:
        """Conta o desfecho a quem pôs o pedido na fila e está esperando."""
        if self.settings.data_dir is not None and results.is_open(self.settings.data_dir, self.app_id):
            with suppress(OSError):
                results.reply(self.settings.data_dir, self.app_id, request_id, text, ok=ok)

    def _publish_others(self) -> None:
        if self.settings.data_dir is not None and results.is_open(self.settings.data_dir, self.app_id):
            with suppress(OSError):
                results.publish_others(self.settings.data_dir, self.app_id, [self._shared_cost, self._closed_cost])

    @staticmethod
    def _add_cost(spent: results.Spent, usage: Mapping[str, int], cost: float) -> results.Spent:
        return results.Spent(spent.name, dict(Counter(spent.usage) + Counter(usage)), spent.cost + cost)

    def _on_seed(self, seed: Seed) -> None:
        self._shared_cost = self._add_cost(self._shared_cost, seed.usage, seed.cost)
        self._publish_others()

    # ---------- limite de uso ----------

    def _on_limit(self, session: Session) -> None:
        resets_at = session.result.resets_at if session.result else None
        key = "limit.paused" if resets_at and session.kind is SessionKind.INSTANCE else "limit.paused_unknown"
        text = t(key, self.language, name=session.label, time=clock(resets_at) if resets_at else "?")
        self.panel_for(session)._error(text)
        self.notify(text, severity="warning", timeout=15, markup=False)

    async def resume_due(self) -> None:
        """Retoma as instâncias cujo limite já liberou. O Orquestrador espera o usuário."""
        for session in self.instances:
            resets_at = session.result.resets_at if session.result else None
            if (session.status is SessionStatus.PAUSED and resets_at is not None
                    and time.time() >= resets_at + RESUME_GRACE):
                await self.resume(session)

    async def resume(self, session: Session) -> bool:
        """Continua a tarefa na mesma conversa; a fila de mensagens segue quando ela terminar."""
        if session.status is not SessionStatus.PAUSED:
            return False
        panel = self.panel_for(session)
        sent = await panel.send(panel.resume_text())
        session.status = SessionStatus.RUNNING  # até o worker começar: não retoma duas vezes
        self._publish(session)
        return sent

    async def _resume_by_command(self, request: spawn.ResumeRequest) -> None:
        session = self.instance_by_number(request.number)
        if session is None:
            self._reply(request.id, f"there is no instance {request.number}.", ok=False)
        elif await self.resume(session):
            self._reply(request.id, f"resumed instance {session.number} · {session.title}")
        else:
            self._reply(request.id, f"instance {session.number} is not paused by the usage limit.", ok=False)

    def _paused_namesake(self, name: str | None) -> Session | None:
        """Recriar uma instância parada no limite perderia a conversa e pagaria o contexto de novo."""
        return next((s for s in self.instances if s.status is SessionStatus.PAUSED and s.title == name), None)

    # ---------- envio automático (modo guiado) ----------

    def _warn_orchestrator(self, text: str) -> None:
        self.notify(text, severity="warning", markup=False)
        if self.orchestrator is not None and not self.leaving:
            self.panel_for(self.orchestrator)._error(text)

    async def _on_turn_end(self, session: Session) -> None:
        """Fim de uma vez pedida, uma única vez por resposta (o status é publicado em outras horas também)."""
        reply = turn_reply(session)
        if (session.id not in self.sessions or session.is_busy or reply is None
                or self._ended.get(session.id) is reply):
            return
        self._ended[session.id] = reply
        stopped = self._stopped.pop(session.id, None) is reply
        finished = session.status is SessionStatus.READY and not stopped
        if session.status is SessionStatus.PAUSED:
            self._on_limit(session)
            return  # a fila espera a retomada
        if session.kind is SessionKind.ORCHESTRATOR:
            if finished and self.config.sends_automatically:
                await self._send_from_reply(reply.content)
        elif finished:
            await self._pump_outbox(session)
        else:
            self._discard_outbox(session, "guided.reason_stopped" if stopped else "guided.reason_error")

    async def _send_from_reply(self, reply: str) -> None:
        """Manda cada bloco ```send da resposta do Orquestrador."""
        # Há CLIs que imprimem a resposta final duas vezes: bloco idêntico só vai uma vez.
        blocks = list(dict.fromkeys(extract_sends(reply)))
        for block in blocks[:MAX_SENDS_PER_REPLY]:
            await self._send_block(block)
        if len(blocks) > MAX_SENDS_PER_REPLY:
            self._warn_orchestrator(t("guided.over_limit", self.language, limit=MAX_SENDS_PER_REPLY,
                                      count=len(blocks) - MAX_SENDS_PER_REPLY))

    async def _send_block(self, block: SendBlock) -> None:
        session = self.instance_by_number(block.number) if block.number else None
        problem = ("guided.no_target" if session is None and block.target != "new"
                   else "guided.empty" if not block.text
                   else "guided.ambiguous" if block.ambiguous else None)
        if problem:
            self._warn_orchestrator(t(problem, self.language, target=block.target or "?"))
            return
        if session is None:
            session = await self.add_session(
                title=block.name and block.name[:spawn.NAME_MAX].strip(), activate=False)
            if self.leaving:  # a sessão pode ter ficado sem painel
                return
        await self._deliver(session, block.text)

    async def _deliver(self, session: Session, text: str) -> bool:
        """Mensagem do Orquestrador para a instância; True se ela está ocupada e o texto vai esperar."""
        queue = self._outbox.setdefault(session.id, deque())
        waits = bool(queue) or not self._is_free(session)
        queue.append(text)
        heading = t("guided.queued" if waits else "guided.sent", self.language, name=session.label)
        self._note_orchestrator(f"{heading}\n{text}")
        if not waits:
            await self._pump_outbox(session)
        self._publish(session)  # já conta como trabalhando: um `wait` logo depois espera por ela
        return waits

    async def _send_by_command(self, request: spawn.SendRequest) -> None:
        session = self.instance_by_number(request.number)
        if session is None:
            self._reply(request.id, f"there is no instance {request.number}.", ok=False)
            return
        waits = await self._deliver(session, request.prompt)
        self._reply(request.id, f"{'queued for' if waits else 'sent to'} instance {session.number} · {session.title}")

    def _idle_hint(self, created: Session) -> str:
        """Lembra quem criou de que havia instâncias livres com contexto."""
        idle = [f"{s.number} · {s.title}" for s in self.instances
                if s is not created and s.runs and self._is_free(s)]
        return f"\nIdle instances that keep their context (fnk-swarm send): {', '.join(idle)}" if idle else ""

    @staticmethod
    def _is_free(session: Session) -> bool:
        """Sem vez em curso nem mensagem recém-enviada cuja vez ainda vai começar."""
        return not session.is_busy and session.status is not SessionStatus.PAUSED and not (
            session.messages and session.messages[-1].role is Role.USER)

    async def _pump_outbox(self, session: Session) -> None:
        """Entrega a próxima mensagem à instância livre; as outras esperam o fim da vez."""
        queue = self._outbox.get(session.id)
        if not queue or not self._is_free(session) or session.id not in self.sessions:
            return
        panel = self.panel_for(session)
        panel._note(t("guided.from_orchestrator", self.language))
        await panel.send(queue.popleft())

    def _discard_outbox(self, session: Session, reason: str) -> None:
        queue = self._outbox.pop(session.id, None)
        if not queue:
            return
        text = t("guided.discarded", self.language, count=len(queue), name=session.label,
                 reason=t(reason, self.language))
        self._warn_orchestrator(text)
        if session.id in self.sessions:
            self.panel_for(session)._error(text)

    async def start_orchestrator(self) -> Session:
        """Cria (ou reaproveita) a sessão Orchestrator no topo, parada: nada roda até o usuário pedir."""
        if self.orchestrator is not None:
            return self.orchestrator
        return await self.add_session(
            SessionKind.ORCHESTRATOR,
            agent=self.config.default_agent,
            title=t("orchestrator.title", self.language),
        )

    async def drain_spawn_queue(self) -> list[Session]:
        """Executa, na ordem, os pedidos de `fnk-swarm spawn`/`new`/`delete`. Devolve as criadas."""
        if self.settings.data_dir is None or self._drain_lock.locked():
            return []  # o que sobrar fica para a próxima volta, depois do que já está em curso
        created = []
        async with self._drain_lock:
            # Sem terminal, não pega pedidos sem dono: podem ser para um app aberto em outra pasta.
            unowned = self.host is None or self.host.attached
            for request in spawn.drain(self.settings.data_dir, owner=self.app_id, unowned=unowned):
                if isinstance(request, spawn.DeleteRequest):
                    for number in request.numbers:
                        await self._delete_by_command(number)
                    continue
                if isinstance(request, (spawn.SendRequest, spawn.ResumeRequest)):
                    if self.leaving:
                        continue
                    if isinstance(request, spawn.SendRequest):
                        await self._send_by_command(request)
                    else:
                        await self._resume_by_command(request)
                    continue
                if paused := self._paused_namesake(request.name):
                    self._reply(request.id, f"not created: instance {paused.number} · {paused.title} is paused by "
                                f"the usage limit and keeps its conversation. Use: fnk-swarm resume {paused.number}",
                                ok=False)
                    continue
                spec = spec_for(request.agent or self.config.default_agent, self.agent_specs)
                option = ("--model" if request.model and not spec.model_args
                          else "--mcp" if request.mcp is not None and not spec.no_mcp_args else "")
                if option:
                    self._reply(request.id, f"not created: {option} is not available for {spec.name}.", ok=False)
                    continue
                session = await self.add_session(
                    SessionKind.INSTANCE, agent=request.agent, title=request.name, prompt=request.prompt,
                    activate=False, worktree=request.worktree, model=request.model, mcp=request.mcp,
                )
                created.append(session)
                self._reply(request.id, f"created instance {session.number} · {session.title}{self._idle_hint(session)}")
        return created

    async def _delete_by_command(self, number: int) -> None:
        if self.leaving:  # a saída pode ter começado no número anterior
            return
        session = self.instance_by_number(number)
        if session is None:
            text = t("notify.no_instance", self.language, number=number)
            self.notify(text, severity="warning")
        else:
            await self.remove_session(session.id, by_command=True)
            if self.leaving:
                return
            text = t("notify.deleted", self.language, name=session.label)
            self.notify(text, markup=False)
        self._note_orchestrator(text)

    def next_instance_number(self) -> int:
        """Menor número livre (preenche buracos)."""
        used = {s.number for s in self.instances}
        return next(n for n in count(1) if n not in used)

    def next_instance_name(self) -> str:
        return instance_name(self.next_instance_number())

    def activate(self, session_id: str | None, *, focus_input: bool = False) -> None:
        """Mostra a sessão. Por padrão NÃO entra no Input (fica em NORMAL)."""
        self.active_id = session_id
        self.sidebar.set_active(session_id)
        self._sync_workspace()
        self._refresh_chrome()
        self.call_after_refresh(self._focus_workspace, focus_input)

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

    def _focus_workspace(self, focus_input: bool = False) -> None:
        if self.leaving:  # agendada por `activate`: a tela pode ter sumido antes
            return
        panel = self.active_panel()
        if self.view == "settings":
            settings = self.query_one(SettingsView)
            if not settings.has_focus_within:  # um `delete` da fila não tira o usuário do campo
                settings.focus_first()
            return
        if panel and self.view == "terminal" and focus_input:
            panel.focus_input()  # INSERT só quando pedido (nova instância nomeada, `i`)
            return
        focused = self.focused
        if focused is not None and self.sidebar_visible and self.sidebar in focused.ancestors:
            return  # navegando pela sidebar: o foco fica lá (NORMAL)
        if panel and self.view == "terminal":
            panel.focus_output()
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
    async def _on_status_changed(self, event: AgentPanel.StatusChanged) -> None:
        if self.leaving:  # nem mostra, nem entrega o que esperava o fim da vez
            return
        self.sidebar.update_session(event.session)
        if event.session.id == self.active_id and self.view == "diff":
            self._sync_workspace()
        await self._on_turn_end(event.session)
        self._publish(event.session)

    @on(AgentPanel.LocalCommand)
    async def _on_local_command(self, event: AgentPanel.LocalCommand) -> None:
        if event.name == "new":
            await self.add_session(title=event.args[:spawn.NAME_MAX].strip() or None, focus_input=True)
        elif event.name == "delete":
            numbers = event.args.split()
            if not numbers or not all(re.fullmatch(r"[0-9]{1,6}", n) for n in numbers):
                self.notify(t("slash.delete_usage", self.language), severity="warning")
                return
            for number in dict.fromkeys(map(int, numbers)):
                await self._delete_by_command(number)
        elif event.name == "diff":
            self.query_one(FolderTabs).select("diff")
        elif event.name == "help":
            self.action_help()

    @on(SettingsView.Saved)
    def _on_settings_saved(self, event: SettingsView.Saved) -> None:
        self.update_config(event.config)
        self.notify(t("notify.saved", self.language))

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if isinstance(self.screen, ModalScreen) and action in _GLOBAL_ACTIONS:
            return False
        if action == "switch_view":  # com o menu de sugestões aberto, Tab completa
            panel = self.active_panel()
            if panel is not None and panel.suggestions.is_open:
                return False
        return True

    # ---------- ações ----------

    def _models(self) -> dict[str, tuple[str, ...]]:
        return {s.name: s.models for s in self.agent_specs if s.models}

    def action_new_agent(self) -> None:
        """`n` / `Ctrl+N`: pede o nome (próximo `instance N`) e o agente (o padrão) e cria."""
        suggested = self.next_instance_name()
        self.push_screen(
            NameScreen(suggested, self.agent_options(), self.config.default_agent, self._models()),
            lambda result: self._create_named_instance(result, suggested),
        )

    async def _create_named_instance(self, result: tuple[str, str, bool, str | None, tuple[str, ...] | None] | None,
                                     suggested: str) -> None:
        if not result:
            return
        name, agent, worktree, model, mcp = result
        if self.view == "settings":
            self.query_one(FolderTabs).select("terminal")
        await self.add_session(SessionKind.INSTANCE, agent=agent, title=self._own_name(name, suggested),
                               focus_input=True, worktree=worktree, model=model, mcp=mcp)

    @staticmethod
    def _own_name(name: str, suggested: str) -> str | None:
        """Nome sugerido aceito = None: o número pode ter mudado com o diálogo aberto (fila)."""
        return None if name == suggested else name

    def action_insert(self) -> None:
        """`i`: entra no modo INSERT no Input da sessão ativa."""
        panel = self.active_panel()
        if panel is None:
            return
        if self.view != "terminal":
            self.query_one(FolderTabs).select("terminal")
        panel.focus_input()

    def on_paste(self, event: events.Paste) -> None:
        """Colar em NORMAL (foco na saída ou na sidebar): o texto vai para o campo da sessão ativa."""
        panel = self.active_panel()
        if (panel is None or not event.text or isinstance(self.screen, ModalScreen)
                or isinstance(self.focused, Input | TextArea)):
            return
        self.action_insert()
        panel.prompt_input._insert(event.text, *panel.prompt_input.selection)

    def action_rename(self) -> None:
        session = self.active_session
        if session is None:
            return
        if session.kind is SessionKind.ORCHESTRATOR:
            self.notify(t("notify.cannot_rename", self.language), severity="warning")
            return
        self.push_screen(NameScreen(session.title),
                         lambda result: self.rename_session(session.id, result[0] if result else None))

    def rename_session(self, session_id: str, name: str | None) -> None:
        """Novo título na sidebar e no cabeçalho; `agent_session` (contexto do agente) não muda."""
        session = self.sessions.get(session_id)
        if not name or session is None or session.kind is SessionKind.ORCHESTRATOR:
            return
        session.title = name
        self.sidebar.update_session(session)
        self.panel_for(session).relabel()
        self._show_number(session)
        self._publish(session)
        self.notify(t("notify.renamed", self.language, name=name))

    def action_copy_reply(self) -> None:
        panel = self.active_panel()
        if panel is None:
            self.notify(t("notify.nothing_to_copy", self.language))
            return
        panel.copy_last_reply()

    def action_copy_prompt(self, index: int) -> None:
        panel = self.active_panel()
        if panel is None or self.view != "terminal":
            return
        panel.copy_block(index)

    def action_new_agent_prompt(self) -> None:
        suggested = self.next_instance_name()
        self.push_screen(
            PromptScreen(suggested, self.agent_options(), self.config.default_agent, self._models()),
            lambda result: self._start_agent_with_prompt(result, suggested),
        )

    async def _start_agent_with_prompt(self, result: tuple[str, str, str, bool, str | None, tuple[str, ...] | None] | None,
                                       suggested: str) -> None:
        if not result:
            return
        name, prompt, agent, worktree, model, mcp = result
        if self.view == "settings":
            self.query_one(FolderTabs).select("terminal")
        await self.add_session(SessionKind.INSTANCE, agent=agent, title=self._own_name(name, suggested),
                               prompt=prompt, worktree=worktree, model=model, mcp=mcp)

    def action_open_settings(self) -> None:
        self.query_one(FolderTabs).select("settings")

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

    def action_close_session(self) -> None:
        """`Ctrl+W`: o mesmo que `d`, na sessão ativa. Nada encerra uma instância sem confirmação."""
        self._confirm_delete(self.active_session)

    async def remove_session(self, session_id: str, *, by_command: bool = False) -> None:
        """Para o agente (se RUNNING), tira painel e item da sidebar e ativa a vizinha.

        O worktree da instância é tratado em segundo plano (`_discard_worktree`).
        """
        if session_id not in self.sessions:
            return  # já está sendo fechada (ex.: `delete` da fila e Ctrl+W ao mesmo tempo)
        index = list(self.sessions).index(session_id)
        session = self.sessions.pop(session_id)
        self._discard_outbox(session, "guided.reason_deleted")
        self._ended.pop(session_id, None)
        self._stopped.pop(session_id, None)
        if session.number is not None and self.settings.data_dir is not None:
            results.withdraw(self.settings.data_dir, self.app_id, session.number)
            self._closed_cost = self._add_cost(self._closed_cost, session.usage, session.cost)
            self._publish_others()
        panel = self.panel_for(session)
        runs = [w for w in self.workers if w.node is panel and w.group == "run"]
        panel.cancel_run()
        if session.worktree is not None:
            self.run_worker(self._discard_worktree(session, runs, by_command), group="worktree")
        await panel.remove()
        with self._until_leaving():
            await self.sidebar.remove_session(session_id)
            if self.active_id != session_id:
                self._refresh_chrome()
                return
            remaining = list(self.sessions)
            self.activate(remaining[min(index, len(remaining) - 1)] if remaining else None)

    def action_delete_agent(self) -> None:
        """`d`: deleta a instância selecionada na sidebar (ou a ativa), após confirmação."""
        self._confirm_delete(self.sidebar.highlighted_session() or self.active_session)

    def _confirm_delete(self, session: Session | None) -> None:
        if session is None:
            return
        if session.kind is SessionKind.ORCHESTRATOR:
            self.notify(t("notify.cannot_delete", self.language), severity="warning")
            return

        async def confirmed(ok: bool | None) -> None:
            if ok and session.id in self.sessions:
                await self.remove_session(session.id)
                self.notify(t("notify.deleted", self.language, name=session.label), markup=False)

        self.push_screen(ConfirmScreen(t("delete.title", self.language, name=session.label)), confirmed)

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
        """Esc: 1) sai do campo de texto (INSERT -> NORMAL) sem parar o agente;
        2) em NORMAL, para o agente que está rodando; 3) senão, volta para a sidebar."""
        panel = self.active_panel()
        focused = self.focused
        if isinstance(focused, (Input, TextArea)):
            if panel is not None and focused is panel.prompt_input:
                panel.focus_output()
            elif self.view == "settings":
                self.query_one(SettingsView).focus()
            else:
                self.set_focus(None)
            return
        if panel and panel.cancel_run():
            self._stopped[panel.session.id] = turn_reply(panel.session)
            self._discard_outbox(panel.session, "guided.reason_stopped")
            self.notify(t("terminal.stopped", self.language))
            return
        if self.sidebar_visible:
            self.sidebar.focus_session(self.active_session)
        else:
            self.set_focus(None)


# ---------- linha de comando ----------

WAIT_SECONDS = 570.0  # abaixo dos 10 minutos que o Bash do Claude Code aceita no máximo


def instance_number(text: str) -> int:
    if not re.fullmatch(r"[0-9]{1,6}", text) or int(text) == 0:
        raise argparse.ArgumentTypeError(f"{text!r} is not an instance number (1, 2, 3...)")
    return int(text)


def wait_seconds(text: str) -> float:
    try:
        seconds = float(text)
    except ValueError:
        seconds = -1.0
    if not 0 <= seconds <= 24 * 60 * 60:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number of seconds")
    return seconds


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fnk-swarm",
        description="FNK Swarm: orchestrate terminal AI agents (Claude Code, OpenCode, Codex...) "
        "in the current folder.",
    )
    parser.add_argument("-V", "--version", action="version", version=f"fnk-swarm {__version__}")
    sub = parser.add_subparsers(dest="command")
    sp = sub.add_parser("spawn", help="queue a new agent instance in the running FNK Swarm")
    sp.add_argument("--name", required=True, help="instance name shown in the sidebar")
    sp.add_argument("--prompt", required=True, help="task sent to the agent")
    sp.add_argument("--agent", default=None, help="agent CLI (default: the one in Settings)")
    new = sub.add_parser("new", help="create an instance in the running FNK Swarm")
    new.add_argument("--name", default=None, help="instance name (default: 'instance N')")
    new.add_argument("--prompt", default=None, help="task sent to the agent (default: none, stays idle)")
    new.add_argument("--agent", default=None, help="agent CLI (default: the one in Settings)")
    new.add_argument("--main", action="store_true",
                     help="work in the current folder instead of a new git worktree")
    new.add_argument("--model", default=None, help="model of the instance, such as haiku (default: the agent's own)")
    new.add_argument("--mcp", type=mcp_servers, default=None, metavar="SERVERS",
                     help="all (default), none, or the names of the MCP servers to load, separated by commas")
    send = sub.add_parser("send", help="send another task to an instance, which keeps its context")
    send.add_argument("number", type=instance_number, help="instance number shown in the sidebar")
    send.add_argument("--prompt", required=True, help="task sent to the agent")
    resume = sub.add_parser("resume", help="resume an instance paused by the usage limit, in the same conversation")
    resume.add_argument("number", type=instance_number, help="instance number shown in the sidebar")
    delete = sub.add_parser("delete", help="delete instances of the running FNK Swarm by number")
    delete.add_argument("numbers", nargs="+", type=instance_number, metavar="number",
                        help="instance number shown in the sidebar")
    result = sub.add_parser("result", help="print the last answer of an instance")
    result.add_argument("numbers", nargs="+", type=instance_number, metavar="number",
                        help="instance number shown in the sidebar")
    result.add_argument("--full", action="store_true", help="the whole text instead of a summary")
    wait = sub.add_parser("wait", help="wait for instances to finish and print their results")
    wait.add_argument("numbers", nargs="*", type=instance_number, metavar="number",
                      help="instance numbers (default: all)")
    wait.add_argument("--any", action="store_true", help="return as soon as one of them finishes")
    wait.add_argument("--timeout", type=wait_seconds, default=WAIT_SECONDS, metavar="S",
                      help=f"give up after this many seconds (default: {WAIT_SECONDS:.0f})")
    merge = sub.add_parser("merge", help="bring the changes of an instance to the current checkout, without committing")
    merge.add_argument("number", type=instance_number, help="instance number shown in the sidebar")
    sub.add_parser("cost", help="tokens and cost (at API prices) of each session of the running FNK Swarm")
    sub.add_parser("list", help="show every folder where FNK Swarm is running, with its instances")
    stop = sub.add_parser("stop", help="end FNK Swarm in the current folder, with all its agents")
    stop.add_argument("--all", action="store_true", help="end it in every folder, from anywhere")
    sub.add_parser("update", help="reinstall fnk-swarm from the git source it was installed from")
    return parser


def mcp_servers(text: str) -> list[str] | None:
    """`--mcp`: None = todos, [] = nenhum."""
    if text.strip() in ("all", "none"):
        return None if text.strip() == "all" else []
    names = [name.strip() for name in text.split(",") if name.strip()]
    if not names:
        raise argparse.ArgumentTypeError("expected all, none or server names")
    return names


def run_update() -> int:
    """`fnk-swarm update`: `uv tool install --force git+<origem da instalação>`."""
    source = update.install_source()
    if source is None:
        print("fnk-swarm: not installed from git (editable or local install): use git pull instead.",
              file=sys.stderr)
        return 1
    argv = update.update_argv(source)
    manual = f"uv tool install --force {source.requirement}"
    if argv is None:
        print(f"fnk-swarm: uv not found in PATH. Install uv and run: {manual}", file=sys.stderr)
        return 1
    print(f"$ {manual}", flush=True)
    with update.executables_aside():
        code = subprocess.run(argv, check=False).returncode
    if code != 0:
        print(f"fnk-swarm: update failed (code {code}). Close FNK Swarm and run: {manual}",
              file=sys.stderr)
    elif background.SUPPORTED:
        print("fnk-swarm: sessions already running keep the old version. To switch, run "
              "`fnk-swarm stop --all` (it ends the agents of every folder) and open them again.")
    return code


def run_stop(everywhere: bool = False) -> int:
    """`fnk-swarm stop`: encerra o processo de fundo desta pasta (`--all`: de todas) e os agentes dele."""
    if os.environ.get(spawn.OWNER_ENV):
        print("fnk-swarm: stop can't be used by an agent.", file=sys.stderr)
        return 2
    settings = load_settings()
    if everywhere:
        return stop_everywhere(settings.data_dir)
    running = (background.SUPPORTED and settings.data_dir is not None
               and background.stop(background.endpoint(settings.data_dir, Path.cwd())))
    print("stopped" if running
          else "fnk-swarm: nothing is running in this folder (see where: fnk-swarm list; end all: fnk-swarm stop --all)")
    return 0


def run_list() -> int:
    """`fnk-swarm list`: as pastas com processo de fundo vivo e as sessões de cada uma."""
    data_dir = load_settings().data_dir
    found = False
    for where in background.known(data_dir) if background.SUPPORTED and data_dir is not None else []:
        owner = background.owner_of(data_dir, where.cwd)
        if owner is None:  # o processo morreu à força
            continue
        found = True
        print(where.cwd)
        for record in (results.read(data_dir, owner, 0), *results.read_all(data_dir, owner)):
            if record is not None:
                print(f"  {results.heading_of(record)}")
    if not found:
        print("fnk-swarm: nothing is running in any folder")
    return 0


def stop_everywhere(data_dir: Path | None) -> int:
    """Encerra uma pasta por vez, dizendo qual; a que falhar não impede as outras."""
    stopped = failed = 0
    for where in background.known(data_dir) if background.SUPPORTED and data_dir is not None else []:
        try:
            if background.stop(where):
                stopped += 1
                print(f"stopped: {where.cwd}", flush=True)
        except background.BackgroundError as exc:
            failed += 1
            print(f"fnk-swarm: {where.cwd}: {exc}", file=sys.stderr)
    if not stopped and not failed:
        print("fnk-swarm: nothing is running in any folder")
    return 1 if failed else 0


def run_attached(data_dir: Path, cwd: Path) -> int:
    """Conecta este terminal ao processo de fundo da pasta, subindo-o se preciso."""
    from fnk_swarm.attach import attach  # usa termios: não existe no Windows

    message = attach(background.connect_or_start(background.endpoint(data_dir, cwd)))
    if not message:
        print("fnk-swarm: connection lost. Run fnk-swarm again to reconnect.", file=sys.stderr)
        return 1
    print(message)
    return 0


def queue_owner(data_dir: Path) -> str | None:
    """Id do app que iniciou este agente ou, num terminal avulso, do que roda nesta pasta."""
    return os.environ.get(spawn.OWNER_ENV, "").strip() or background.owner_of(data_dir, Path.cwd())


def print_reply(data_dir: Path, path: Path, queued: str) -> int:
    """Desfecho do pedido, se o app que o atende está aberto; senão, só avisa que entrou na fila."""
    owner = queue_owner(data_dir)
    answer = (results.wait_reply(data_dir, owner, path.stem)
              if owner and results.is_open(data_dir, owner) else None)
    if answer is None:
        print(f"queued {queued} -> {path.name}")
        return 0
    ok, text = answer
    print(text if ok else f"fnk-swarm: {text}", file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 2


def run_spawn(name: str, prompt: str, agent: str | None) -> int:
    settings = load_settings()
    if settings.data_dir is None:  # pragma: no cover - load_settings sempre resolve
        raise ConfigError("diretório de dados indefinido")
    if agent and find_executable(agent) is None and agent not in {s.name for s in KNOWN_AGENTS}:
        print(f"fnk-swarm: warning: agent {agent!r} not found in PATH", file=sys.stderr)
    path = spawn.enqueue(settings.data_dir, name, prompt, agent, owner=queue_owner(settings.data_dir))
    return print_reply(settings.data_dir, path, repr(name))


def run_new(name: str | None, prompt: str | None, agent: str | None, worktree: bool,
            model: str | None = None, mcp: Sequence[str] | None = None) -> int:
    data_dir = load_settings().data_dir
    if data_dir is None:  # pragma: no cover - load_settings sempre resolve
        raise ConfigError("diretório de dados indefinido")
    path = spawn.enqueue_new(data_dir, name=name, prompt=prompt, agent=agent, worktree=worktree,
                             model=model, mcp=mcp, owner=queue_owner(data_dir))
    if agent and find_executable(agent.strip()) is None:
        print(f"fnk-swarm: warning: agent {agent!r} not found in PATH", file=sys.stderr)
    return print_reply(data_dir, path, f"new {name or 'instance'!r}")


def run_send(number: int, prompt: str) -> int:
    data_dir, owner = open_app()
    path = spawn.enqueue_send(data_dir, number, prompt, owner=owner)
    return print_reply(data_dir, path, f"message for instance {number}")


def run_resume(number: int) -> int:
    data_dir, owner = open_app()
    return print_reply(data_dir, spawn.enqueue_resume(data_dir, number, owner=owner), f"resume {number}")


def run_delete(numbers: Sequence[int]) -> int:
    data_dir = load_settings().data_dir
    if data_dir is None:  # pragma: no cover - load_settings sempre resolve
        raise ConfigError("diretório de dados indefinido")
    path = spawn.enqueue_delete(data_dir, numbers, owner=queue_owner(data_dir))
    print(f"queued delete {', '.join(map(str, numbers))} -> {path.name}")
    return 0


def open_app() -> tuple[Path, str]:
    """(pasta de dados, id do app) de quem responde aos comandos que leem as instâncias."""
    data_dir = load_settings().data_dir
    if data_dir is None:  # pragma: no cover - load_settings sempre resolve
        raise ConfigError("diretório de dados indefinido")
    owner = queue_owner(data_dir)
    if not owner or not results.is_open(data_dir, owner):
        raise ValueError("no FNK Swarm is running in this folder.")
    return data_dir, owner


def tree_of(record: results.Record) -> git_worktree.Worktree | None:
    if not record.tree:
        return None
    path, repo = Path(record.tree["path"]), Path(record.tree["repo"])
    return git_worktree.Worktree(path, path, record.tree["branch"], record.tree["base"], repo)


def render_result(record: results.Record, *, full: bool = False) -> str:
    changes = None
    if (tree := tree_of(record)) and record.state not in ("idle", "running"):
        with suppress(git_worktree.WorktreeError, OSError):  # a resposta importa mais que a lista
            changes = git_worktree.changes(tree)
    return results.render(record, full=full, changes=changes)


def run_result(numbers: Sequence[int], full: bool) -> int:
    data_dir, owner = open_app()
    code = 0
    for number in dict.fromkeys(numbers):
        record = results.read(data_dir, owner, number)
        if record is None:
            print(f"fnk-swarm: there is no instance {number}.", file=sys.stderr)
            code = 2
        else:
            print(render_result(record, full=full))
    return code


def run_wait(numbers: Sequence[int], timeout: float, first: bool = False) -> int:
    data_dir, owner = open_app()
    states, finished = results.wait(data_dir, owner, numbers, timeout=timeout, first=first)
    if not states:
        print("no instance is running." if first else "there are no instances.")
    for number, record in states.items():
        print(render_result(record) if record else f"## {number}: there is no such instance")
    if not finished:
        print(f"fnk-swarm: still running after {timeout:.0f} s. Run wait again to keep waiting.", file=sys.stderr)
        return 3
    return 0 if all(states.values()) else 2


def run_merge(number: int) -> int:
    data_dir, owner = open_app()
    record = results.read(data_dir, owner, number)
    if record is None:
        raise ValueError(f"there is no instance {number}.")
    if record.state in ("running", "limit"):
        raise ValueError(f"instance {number} has not finished its task. Run: fnk-swarm wait {number}")
    tree = tree_of(record)
    if tree is None:
        raise ValueError(f"instance {number} works in the current folder: there is nothing to merge.")
    try:
        files = git_worktree.merge(tree)
    except git_worktree.WorktreeError as exc:
        if exc.reason != "conflict":
            raise ValueError(f"not merged: {exc}") from exc
        raise ValueError(f"not merged: the changes conflict with {tree.repo}. Nothing was changed there.\n"
                         f"{exc.detail[:results.SUMMARY_CHARS]}") from exc
    if files:
        print(f"merged instance {number} · {record.name} into {tree.repo}, without committing:")
        print("\n".join(files))
    else:
        print(f"instance {number} · {record.name} has no new changes to merge.")
    return 0


def run_cost() -> int:
    rows = results.read_costs(*open_app())
    print(results.render_costs(rows) if rows else "nothing spent yet (only Claude Code reports its usage).")
    return 0


def main(argv: Sequence[str] | None = None) -> None:
    """Ponto de entrada do comando `fnk-swarm` (Linux, Windows e macOS)."""
    args = build_parser().parse_args(argv)
    try:
        if args.command == "update":
            raise SystemExit(run_update())
        if args.command == "list":
            raise SystemExit(run_list())
        if args.command == "stop":
            raise SystemExit(run_stop(args.all))
        if args.command in ("spawn", "new", "send", "resume", "delete", "result", "wait", "merge", "cost"):
            try:
                if args.command == "new":
                    code = run_new(args.name, args.prompt, args.agent, not args.main, args.model, args.mcp)
                elif args.command == "delete":
                    code = run_delete(args.numbers)
                elif args.command == "send":
                    code = run_send(args.number, args.prompt)
                elif args.command == "resume":
                    code = run_resume(args.number)
                elif args.command == "cost":
                    code = run_cost()
                elif args.command == "result":
                    code = run_result(args.numbers, args.full)
                elif args.command == "wait":
                    code = run_wait(args.numbers, args.timeout, args.any)
                elif args.command == "merge":
                    code = run_merge(args.number)
                else:
                    code = run_spawn(args.name, args.prompt, args.agent)
                raise SystemExit(code)
            except (ValueError, OSError) as exc:
                print(f"fnk-swarm: {exc}", file=sys.stderr)
                raise SystemExit(2) from exc
        cwd = Path.cwd()  # agentes e Orquestrador rodam na pasta de onde o usuário chamou
        settings = load_settings(cwd)
        if (background.SUPPORTED and settings.data_dir is not None
                and sys.stdin.isatty() and sys.stdout.isatty()):
            raise SystemExit(run_attached(settings.data_dir, cwd))
        app = FnkSwarmApp(settings=settings, persist=True, poll_spawn=True, cwd=cwd, check_updates=True)
    except (ConfigError, background.BackgroundError) as exc:
        print(f"fnk-swarm: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
    app.run()


if __name__ == "__main__":
    main()
