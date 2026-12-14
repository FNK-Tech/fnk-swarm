"""Aba Terminal de uma sessão: saída do agente CLI em streaming + campo para enviar tarefas.

Cada tarefa roda o CLI em modo não interativo (`AgentSpec.argv`); o prompt vai pelo stdin
quando o CLI aceita. Para o Claude Code a conversa continua entre tarefas
(`--session-id` na primeira, `--resume` nas seguintes).
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from pathlib import Path

from rich.text import Text
from textual import events, on, work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message as TextualMessage
from textual.widgets import Input, Label, RichLog

from fnk_swarm.core.agents import AgentError, AgentNotFound, AgentProcess, AgentSpec
from fnk_swarm.core.models import Message, Role, Session, SessionStatus
from fnk_swarm.styles.theme import TOKENS, secondary_for
from fnk_swarm.widgets._tr import accent_of, tr


def display_command(argv: Sequence[str], limit: int = 120) -> str:
    """`$ claude -p --session-id …` (nome do binário, sem caminho; uma linha só)."""
    text = " ".join([Path(argv[0]).name, *(" ".join(a.split()) for a in argv[1:])])
    return text if len(text) <= limit else text[: limit - 1] + "…"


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
    ) -> None:
        super().__init__(id=f"panel-{session.id}")
        self.session = session
        self.spec = spec
        self.cwd = cwd
        self.env = env
        self.autonomous = autonomous  # Orquestrador no modo autônomo (libera `fnk-swarm spawn`)

    def compose(self) -> ComposeResult:
        yield SessionHeader(self.session)
        yield RichLog(id="output", wrap=True, markup=False, highlight=False, min_width=1, max_lines=5000)
        yield Input(id="prompt")

    def on_mount(self) -> None:
        self.relabel()
        self._note(tr(self, "terminal.waiting", name=self.session.title))

    def relabel(self) -> None:
        self.header.relabel()
        self.query_one("#prompt", Input).placeholder = tr(self, "terminal.placeholder", name=self.session.title)

    @property
    def header(self) -> SessionHeader:
        return self.query_one(SessionHeader)

    @property
    def output(self) -> RichLog:
        return self.query_one("#output", RichLog)

    def on_descendant_focus(self, event: events.DescendantFocus) -> None:
        self.header.set_insert(self.query_one("#prompt", Input).has_focus)

    def on_descendant_blur(self, event: events.DescendantBlur) -> None:
        self.header.set_insert(False)

    def focus_input(self) -> None:
        self.query_one("#prompt", Input).focus()

    # ---------- saída ----------

    def _note(self, text: str, style: str = TOKENS["text-muted"]) -> None:
        self.output.write(Text(text, style=style))

    def _set_status(self, status: SessionStatus) -> None:
        self.session.status = status
        self.post_message(self.StatusChanged(self.session))

    # ---------- tarefas ----------

    async def send(self, text: str) -> bool:
        """Envia `text` como tarefa ao agente e transmite a saída."""
        text = text.strip()
        if not text:
            return False
        if self.session.is_busy:
            self.notify(tr(self, "notify.busy"))
            return False
        self.session.messages.append(Message(Role.USER, text))
        self.output.write(Text.assemble(("❯ ", f"bold {accent_of(self)}"), (text, f"bold {TOKENS['text']}")))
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

    @work(exclusive=True, group="run")
    async def _run(self, prompt: str) -> None:
        session = self.session
        first_run = session.runs == 0
        session.runs += 1
        self._set_status(SessionStatus.RUNNING)
        reply = Message(Role.AGENT, "")
        session.messages.append(reply)
        final = SessionStatus.READY
        proc: AgentProcess | None = None
        try:
            argv = self.spec.argv(prompt, session=session.agent_session, first_run=first_run,
                                  autonomous=self.autonomous)
            self._note(tr(self, "terminal.starting", agent=session.agent))
            self._note(f"$ {display_command(argv)}")
            proc = AgentProcess(argv, cwd=self.cwd, env=self.env)
            await proc.start()
            if self.spec.prompt_via == "stdin":
                await proc.send(prompt)
                await proc.close_stdin()
            async for line in proc.lines():
                reply.content += line + "\n"
                self.output.write(Text.from_ansi(line))
            code = await proc.wait()
            if code == 0:
                self._note(tr(self, "terminal.exit_ok", agent=session.agent), TOKENS["text"])
            else:
                final = SessionStatus.ERROR
                self._note(tr(self, "terminal.exit_error", agent=session.agent, code=code), secondary_for(accent_of(self)))
        except AgentNotFound:
            final = SessionStatus.ERROR
            self._note(tr(self, "terminal.not_found", agent=session.agent), secondary_for(accent_of(self)))
        except AgentError as exc:
            final = SessionStatus.ERROR
            self._note(f"✕ {exc}", secondary_for(accent_of(self)))
        except asyncio.CancelledError:
            self._note(tr(self, "terminal.stopped"), secondary_for(accent_of(self)))
            raise
        finally:
            if proc is not None:
                await proc.stop()
            self._set_status(final)
