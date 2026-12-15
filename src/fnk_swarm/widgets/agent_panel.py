"""Aba Terminal de uma sessão: saída selecionável do agente CLI + campo para enviar tarefas.

- Saída num `VerticalScroll` de `Static` (texto selecionável com o mouse), uma entrada por
  nota/tarefa/resposta. A resposta é texto puro como no terminal (ANSI removido).
- Blocos ```...``` de cada resposta viram a barra `Copy:  [ Prompt 1 ]  [ Prompt 2 ]`;
  clicar (ou `1`..`9` no modo NORMAL) copia o texto limpo do bloco.
- Foco: Input focado = INSERT; saída/sidebar focadas = NORMAL. `i`/`Enter` na saída entram no
  INSERT; `Esc` no Input volta para a saída (NORMAL) sem parar o agente.

Cada tarefa roda o CLI em modo não interativo (`AgentSpec.argv`); o prompt vai pelo stdin
quando o CLI aceita. O Claude Code continua a conversa entre tarefas
(`--session-id` na primeira, `--resume` nas seguintes).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Sequence
from pathlib import Path
from uuid import uuid4

from rich.cells import cell_len
from rich.text import Text
from textual import events, on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message as TextualMessage
from textual.widgets import Input, Label, Static

from fnk_swarm.core.agents import AgentError, AgentNotFound, AgentProcess, AgentSpec
from fnk_swarm.core.models import Message, Role, Session, SessionStatus
from fnk_swarm.core.prompts import extract_code_blocks, with_rule
from fnk_swarm.styles.theme import TOKENS, secondary_for
from fnk_swarm.widgets._tr import accent_of, tr
from fnk_swarm.widgets.banner import SessionLogo

MAX_COPY_KEYS = 9


def display_command(argv: Sequence[str], limit: int = 120) -> str:
    """`$ claude -p --session-id …` (nome do binário, sem caminho; uma linha só)."""
    text = " ".join([Path(argv[0]).name, *(" ".join(a.split()) for a in argv[1:])])
    return text if len(text) <= limit else text[: limit - 1] + "…"


def copy_text(widget, text: str, message: str) -> None:
    """Copia para a área de transferência do terminal (OSC 52) e confirma com notificação."""
    widget.app.copy_to_clipboard(text)
    widget.notify(message)


class SessionHeader(Horizontal):
    """Barra discreta no topo da aba Terminal: sessão, agente e modo do teclado."""

    def __init__(self, session: Session) -> None:
        super().__init__(classes="session-header")
        self.session = session
        self.insert = False

    def compose(self) -> ComposeResult:
        yield Label(id="session-info")
        yield Label(id="mode-badge", classes="-normal")

    def on_mount(self) -> None:
        self.relabel()

    def relabel(self) -> None:
        self.query_one("#session-info", Label).update(
            tr(self, "session.info", title=self.session.title, agent=self.session.agent)
        )
        self.set_insert(self.insert)

    def set_insert(self, insert: bool) -> None:
        self.insert = insert
        badge = self.query_one("#mode-badge", Label)
        badge.update(tr(self, "session.insert" if insert else "session.normal"))
        badge.set_class(insert, "-insert")
        badge.set_class(not insert, "-normal")


class CopyChip(Static):
    """`[ Prompt N ]` clicável: copia o bloco N da resposta."""

    def __init__(self, index: int, text: str) -> None:
        super().__init__(classes="copy-chip")
        self.index = index
        self.text = text
        self.short = False

    def on_mount(self) -> None:
        self.relabel()

    def label_text(self, short: bool = False) -> str:
        return f"[ {self.index} ]" if short else f"[ {tr(self, 'copy.prompt', n=self.index)} ]"

    def relabel(self, short: bool | None = None) -> None:
        if short is not None:
            self.short = short
        self.update(self.label_text(self.short))

    def on_click(self, event: events.Click) -> None:
        event.stop()
        copy_text(self, self.text, tr(self, "notify.prompt_copied", n=self.index))


class CopyBar(Horizontal):
    """`Copy:  [ Prompt 1 ]   [ Prompt 2 ]` logo abaixo de uma resposta com blocos de código.

    Se não couber na largura (medida com `cell_len`), vira `[ 1 ]  [ 2 ]`, sem o rótulo.
    """

    CHIP_GAP = 2  # margin-right dos chips no TCSS

    def __init__(self, blocks: Sequence[str]) -> None:
        super().__init__(classes="copy-bar")
        self.blocks = list(blocks)

    def compose(self) -> ComposeResult:
        yield Label(classes="copy-label")
        for i, block in enumerate(self.blocks, start=1):
            yield CopyChip(i, block)

    def on_mount(self) -> None:
        self.relabel()

    def on_resize(self, event: events.Resize) -> None:
        self.relabel()

    def relabel(self) -> None:
        label = self.query_one(".copy-label", Label)
        label.update(tr(self, "copy.label"))
        chips = list(self.query(CopyChip))
        full = cell_len(tr(self, "copy.label")) + 1 + sum(
            cell_len(c.label_text()) + self.CHIP_GAP for c in chips)
        short = bool(self.size.width) and full > self.size.width
        label.display = not short
        for chip in chips:
            chip.relabel(short)


class OutputView(VerticalScroll):
    """Saída da sessão. Focada = modo NORMAL; `i` ou `Enter` entram no INSERT."""

    BINDINGS = [Binding("i,enter", "insert", "Insert", show=False)]

    def action_insert(self) -> None:
        panel = next((a for a in self.ancestors if isinstance(a, AgentPanel)), None)
        if panel is not None:
            panel.focus_input()


class AgentPanel(Vertical):
    """Uma sessão de agente. Publica StatusChanged para a sidebar e o app."""

    class StatusChanged(TextualMessage):
        def __init__(self, session: Session) -> None:
            super().__init__()
            self.session = session

    def __init__(
        self,
        session: Session,
        spec: AgentSpec,
        *,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
        autonomous: bool = False,
        rule: Callable[[], str] | None = None,
        saver: Callable[[str], str] | None = None,
    ) -> None:
        super().__init__(id=f"panel-{session.id}")
        self.session = session
        self.spec = spec
        self.cwd = cwd
        self.env = env
        self.autonomous = autonomous  # Orquestrador no modo autônomo (libera `fnk-swarm spawn`)
        self.rule = rule  # só o Orquestrador: devolve a regra da config atual
        self.saver = saver  # agente -> regra de economia da config atual ("" = desligada)
        # (conversa, regra) que o agente já recebeu, uma entrada por tipo de regra.
        self._rules_sent: dict[str, tuple[str, str]] = {}
        self._next_agent: AgentSpec | None = None  # troca pedida com uma tarefa em curso
        self.transcript: list[str] = []  # texto puro de tudo o que foi mostrado (testes, cópia)
        self.blocks: list[str] = []  # blocos da última resposta que tinha código (teclas 1..9)

    def compose(self) -> ComposeResult:
        yield SessionHeader(self.session)
        with OutputView(id="output"):
            yield SessionLogo()  # primeiro filho: antes do "pronto" e do prompt inicial
        yield Input(id="prompt")

    def on_mount(self) -> None:
        self.output.anchor()
        self.relabel()
        self._note(tr(self, "terminal.waiting", name=self.session.title))

    def relabel(self) -> None:
        self.header.relabel()
        self.query_one("#prompt", Input).placeholder = tr(self, "terminal.placeholder", name=self.session.title)
        for bar in self.query(CopyBar):
            bar.relabel()

    @property
    def header(self) -> SessionHeader:
        return self.query_one(SessionHeader)

    @property
    def output(self) -> OutputView:
        return self.query_one("#output", OutputView)

    @property
    def prompt_input(self) -> Input:
        return self.query_one("#prompt", Input)

    def plain_text(self) -> str:
        return "\n".join(self.transcript)

    # ---------- foco (INSERT / NORMAL) ----------

    # Blur/Focus de descendentes chegam em qualquer ordem quando o foco troca entre a saída e o
    # Input: o badge é recalculado a partir do estado real, não do evento.
    def on_descendant_focus(self, event: events.DescendantFocus) -> None:
        self.sync_mode()

    def on_descendant_blur(self, event: events.DescendantBlur) -> None:
        self.sync_mode()
        self.call_after_refresh(self.sync_mode)

    def sync_mode(self) -> None:
        self.header.set_insert(self.prompt_input.has_focus)

    def focus_input(self) -> None:
        """Entra no modo INSERT."""
        self.prompt_input.focus()

    def focus_output(self) -> None:
        """Modo NORMAL: foco na saída (atalhos de uma tecla liberados)."""
        self.output.focus()

    # ---------- saída ----------

    def _mount(self, widget: Static, plain: str) -> None:
        self.transcript.append(plain)
        self.output.mount(widget)

    def _note(self, text: str, style: str = TOKENS["text-muted"]) -> None:
        self._mount(Static(Text(text, style=style), classes="note"), text)

    def _error(self, text: str) -> None:
        self._note(text, secondary_for(accent_of(self)))

    def _set_status(self, status: SessionStatus) -> None:
        self.session.status = status
        self.post_message(self.StatusChanged(self.session))

    def last_reply(self) -> str:
        replies = [m.content for m in self.session.messages if m.role is Role.AGENT and m.content.strip()]
        return replies[-1].rstrip("\n") if replies else ""

    def copy_last_reply(self) -> bool:
        reply = self.last_reply()
        if not reply:
            self.notify(tr(self, "notify.nothing_to_copy"))
            return False
        copy_text(self, reply, tr(self, "notify.copied_reply"))
        return True

    def copy_block(self, index: int) -> bool:
        """Copia o bloco `index` (1..9) da última resposta com código."""
        if not 1 <= index <= len(self.blocks):
            self.notify(tr(self, "notify.nothing_to_copy"))
            return False
        copy_text(self, self.blocks[index - 1], tr(self, "notify.prompt_copied", n=index))
        return True

    # ---------- tarefas ----------

    def set_agent(self, spec: AgentSpec) -> None:
        """Troca o CLI a partir da próxima tarefa; com uma em curso, espera ela terminar.

        O outro CLI não conhece a conversa atual: o UUID é novo e a contagem recomeça.
        """
        if self.session.is_busy:
            self._next_agent = spec
            return
        self._next_agent = None
        if spec.name == self.session.agent:
            return
        self.spec = spec
        self.session.agent = spec.name
        self.session.agent_session = str(uuid4())
        self.session.runs = 0
        self.header.relabel()
        self._note(tr(self, "terminal.agent_changed", agent=spec.name))
        self.post_message(self.StatusChanged(self.session))

    async def send(self, text: str) -> bool:
        """Envia `text` como tarefa ao agente e transmite a saída."""
        text = text.strip()
        if not text:
            return False
        if self.session.is_busy:
            self.notify(tr(self, "notify.busy"))
            return False
        self.session.messages.append(Message(Role.USER, text))
        line = Text.assemble(("❯ ", f"bold {accent_of(self)}"), (text, f"bold {TOKENS['text']}"))
        self._mount(Static(line, classes="task"), f"❯ {text}")
        self._run(text)
        return True

    @on(Input.Submitted, "#prompt")
    async def _on_submit(self, event: Input.Submitted) -> None:
        event.stop()
        if await self.send(event.value):
            event.input.clear()

    def cancel_run(self) -> bool:
        if not self.session.is_busy:
            return False
        self.workers.cancel_group(self, "run")
        return True

    def _pending_rules(self) -> dict[str, str]:
        """Regras a enviar nesta tarefa: sem as vazias e as que a conversa atual já recebeu."""
        rules = {
            "rule": self.rule() if self.rule else "",
            "saver": self.saver(self.spec.name) if self.saver else "",
        }
        keeps_context = bool(self.spec.next_run_args)
        conversation = self.session.agent_session
        return {kind: text for kind, text in rules.items()
                if text and not (keeps_context and self._rules_sent.get(kind) == (conversation, text))}

    @work(exclusive=True, group="run")
    async def _run(self, prompt: str) -> None:
        session = self.session
        first_run = session.runs == 0
        session.runs += 1
        rules = self._pending_rules()
        message = with_rule(rules.get("rule", ""), prompt, rules.get("saver", ""))
        self._set_status(SessionStatus.RUNNING)
        reply = Message(Role.AGENT, "")
        session.messages.append(reply)
        final = SessionStatus.READY
        proc: AgentProcess | None = None
        response: Static | None = None
        slot = -1
        body = Text(style=TOKENS["text-soft"])
        try:
            run = {"session": session.agent_session, "first_run": first_run, "autonomous": self.autonomous}
            argv = self.spec.argv(message, **run)
            self._note(tr(self, "terminal.starting", agent=session.agent))
            # Com `prompt_via == "arg"` a linha de comando leva a mensagem: a tela mostra só o pedido.
            self._note(f"$ {display_command(self.spec.argv(prompt, **run))}")
            proc = AgentProcess(argv, cwd=self.cwd, env=self.env)
            await proc.start()
            if self.spec.prompt_via == "stdin":
                await proc.send(message)
            await proc.close_stdin()  # sempre: com o stdin aberto, um CLI que pede confirmação trava
            async for raw in proc.lines():
                line = Text.from_ansi(raw).plain
                reply.content += line + "\n"
                body.append(("\n" if body.plain else "") + line)
                if response is None:
                    response = Static(body, classes="response")
                    slot = len(self.transcript)
                    self.transcript.append("")
                    await self.output.mount(response)
                else:
                    response.update(body)
                self.transcript[slot] = body.plain
            code = await proc.wait()
            if code == 0:
                # Com falha ou cancelamento, a próxima tarefa leva as regras de novo.
                self._rules_sent.update({kind: (session.agent_session, text) for kind, text in rules.items()})
                self._note(tr(self, "terminal.exit_ok", agent=session.agent), TOKENS["text"])
            else:
                final = SessionStatus.ERROR
                self._error(tr(self, "terminal.exit_error", agent=session.agent, code=code))
        except AgentNotFound:
            final = SessionStatus.ERROR
            self._error(tr(self, "terminal.not_found", agent=session.agent))
        except AgentError as exc:
            final = SessionStatus.ERROR
            self._error(f"✕ {exc}")
        except asyncio.CancelledError:
            self._error(tr(self, "terminal.stopped"))
            raise
        finally:
            blocks = extract_code_blocks(reply.content)
            if blocks:
                self.blocks = blocks
                if response is not None:
                    self.output.mount(CopyBar(blocks), after=response)
            if proc is not None:
                await proc.stop()
            self._set_status(final)
            if self._next_agent is not None and self.session.id in self.app.sessions:
                self.set_agent(self._next_agent)
