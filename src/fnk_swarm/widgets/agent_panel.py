"""Aba Terminal de uma sessão: saída selecionável do agente CLI + campo para enviar tarefas.

- Saída num `VerticalScroll` de `Static` (texto selecionável com o mouse), uma entrada por
  nota/tarefa/resposta. A resposta é texto puro como no terminal (ANSI removido).
- Blocos ```...``` de cada resposta viram a barra `Copy:  [ Prompt 1 ]  [ Prompt 2 ]`;
  clicar (ou `1`..`9` no modo NORMAL) copia o texto limpo do bloco.
- Foco: campo focado = INSERT; saída/sidebar focadas = NORMAL. `i`/`Enter` na saída entram no
  INSERT; `Esc` no campo volta para a saída (NORMAL) sem parar o agente.

Cada tarefa roda o CLI em modo não interativo (`AgentSpec.argv`); o prompt vai pelo stdin
quando o CLI aceita. Com `AgentSpec.live_args` (Claude Code) um só processo atende todas as
mensagens da sessão (`core/live.py`); se ele morrer ou for parado, a próxima mensagem sobe outro
que retoma a mesma conversa (`--session-id` na primeira vez, `--resume` depois).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from pathlib import Path
from uuid import uuid4

from rich.cells import cell_len
from rich.text import Text
from textual import events, on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message as TextualMessage
from textual.widget import Widget
from textual.widgets import Label, Static, TextArea

from fnk_swarm.core.agents import AgentError, AgentNotFound, AgentProcess, AgentSpec
from fnk_swarm.core.limits import LimitWatch
from fnk_swarm.core.live import Event, LiveAgent, Turn, result_text
from fnk_swarm.core.models import Message, Role, Session, SessionStatus
from fnk_swarm.core.prompts import extract_code_blocks, with_rule
from fnk_swarm.core.results import TurnResult, read_denied, read_usage
from fnk_swarm.core.shared import Seed
from fnk_swarm.core.slash import parse_local
from fnk_swarm.core.stream import (
    Step,
    StepState,
    assistant_items,
    finished_agent,
    parent_id,
    tool_outcomes,
)
from fnk_swarm.styles.theme import TOKENS, secondary_for
from fnk_swarm.widgets._tr import accent_of, response_color_of, tr
from fnk_swarm.widgets.banner import SessionLogo
from fnk_swarm.widgets.prompt_area import PromptArea
from fnk_swarm.widgets.steps import ActivityLine, StepLine
from fnk_swarm.widgets.suggestions import Suggestions

MAX_COPY_KEYS = 9
MAX_ERROR = 300
TASK_CHUNK = 200  # linhas por `Static`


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
            tr(self, "session.info", title=self.session.title, agent=self.session.agent_label)
            + (f"  •  ${self.session.cost:.2f}" if self.session.cost else "")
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


class Reply:
    """Uma resposta em andamento: a mensagem da sessão e os trechos que a mostram.

    Os passos do agente entram na tela entre os trechos (`split`), nunca no texto da mensagem.
    """

    def __init__(self, panel: AgentPanel, message: Message) -> None:
        self.panel = panel
        self.message = message
        self.widget: Static | None = None  # trecho atual; só aparece quando há texto
        self._last: Static | None = None  # último trecho mostrado (a barra de cópia vem depois)
        self._body = Text()  # a cor é do widget: muda ao vivo nas Settings
        self._slot = -1

    def add(self, text: str) -> None:
        """Acrescenta uma ou mais linhas (ANSI removido)."""
        for raw in text.split("\n"):
            line = Text.from_ansi(raw).plain
            self.message.content += line + "\n"
            self._body.append(("\n" if self.widget is not None or self._body.plain else "") + line)
        if self.widget is None:
            self.widget = self._last = Static(self._body, classes="response")
            self.widget.styles.color = response_color_of(self.panel)
            self._slot = len(self.panel.transcript)
            self.panel._mount(self.widget, self._body.plain)
        else:
            self.widget.update(self._body)
            self.panel.transcript[self._slot] = self._body.plain

    def add_block(self, text: str) -> None:
        """Um bloco de texto do assistente, separado do anterior por uma linha em branco."""
        if not text.strip():
            return
        text = text.strip("\n")
        if self.widget is not None:
            text = "\n" + text
        elif self.message.content:  # trecho novo: a linha em branco fica só na mensagem
            self.message.content += "\n"
        self.add(text)

    def split(self) -> None:
        """O próximo texto começa outro trecho, depois do que entrar na tela agora."""
        self.widget = None
        self._body = Text()

    def close(self) -> None:
        """Fim da resposta: a barra de cópia, se ela trouxe blocos de código."""
        blocks = extract_code_blocks(self.message.content)
        if blocks:
            self.panel.blocks = blocks
            if self._last is not None:
                self.panel._show(CopyBar(blocks), after=self._last)


class AgentPanel(Vertical):
    """Uma sessão de agente. Publica StatusChanged para a sidebar e o app."""

    class StatusChanged(TextualMessage):
        def __init__(self, session: Session) -> None:
            super().__init__()
            self.session = session

    class LocalCommand(TextualMessage):
        """`/new`, `/delete`... enviados no campo: quem executa é o app, não o agente."""

        def __init__(self, name: str, args: str) -> None:
            super().__init__()
            self.name = name
            self.args = args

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
        ponytail: Callable[[str], str] | None = None,
        seed: Callable[[AgentSpec], Awaitable[Seed | None]] | None = None,
        forget_seed: Callable[[Seed], None] = lambda seed: None,
    ) -> None:
        super().__init__(id=f"panel-{session.id}")
        self.session = session
        self.spec = spec
        self.cwd = cwd
        self.env = env
        self.autonomous = autonomous  # Orquestrador no modo autônomo (libera `fnk-swarm spawn`)
        self.rule = rule  # só o Orquestrador: devolve a regra da config atual
        self.saver = saver  # agente -> regra de economia da config atual ("" = desligada)
        self.ponytail = ponytail  # idem, regra do Ponytail (só instâncias)
        self.seed = seed  # contexto inicial compartilhado, para começar uma conversa
        self.forget_seed = forget_seed
        self.options: tuple[str, ...] = ()  # argumentos próprios desta sessão
        self.fork_options: tuple[str, ...] = ()  # os mesmos, se a conversa partiu da semente
        self._forked = ""  # `agent_session` que partiu da semente
        # (conversa, regra) que o agente já recebeu, uma entrada por tipo de regra.
        self._rules_sent: dict[str, tuple[str, str]] = {}
        self._next_agent: AgentSpec | None = None  # troca pedida com uma tarefa em curso
        self._live: LiveAgent | None = None  # processo vivo entre mensagens (`spec.live_args`)
        self._live_key: list[str] = []  # argumentos com que ele subiu: mudou, reinicia
        self._limit = LimitWatch()
        self._spent = 0.0  # último `total_cost_usd` do agente: ele soma toda a conversa
        self._conversation = ""  # `agent_session` que o agente confirmou conhecer
        self._live_reply: Reply | None = None  # resposta à mensagem em curso
        self._extra: Reply | None = None  # resposta de uma vez que o agente começou sozinho
        self._raw_lines: list[str] | None = None  # avisos retidos até saber se o processo subiu
        self._live_stops: set[asyncio.Task[None]] = set()
        root = cwd or Path.cwd()
        self._roots = (root, root.resolve())  # o agente pode informar o caminho sem links simbólicos
        self._steps: dict[str, tuple[StepLine, int]] = {}  # id -> linha e posição no transcript
        self._active_steps: dict[str, Step] = {}  # em andamento, do mais antigo ao mais novo
        self._background: set[str] = set()  # subagentes que seguem depois de a vez acabar
        self.transcript: list[str] = []  # texto puro de tudo o que foi mostrado (testes, cópia)
        self.blocks: list[str] = []  # blocos da última resposta que tinha código (teclas 1..9)

    def compose(self) -> ComposeResult:
        yield SessionHeader(self.session)
        with OutputView(id="output"):
            yield SessionLogo()  # primeiro filho: antes do "pronto" e do prompt inicial
        yield ActivityLine()
        area = PromptArea(id="prompt")
        yield Suggestions(area, lambda: (self.session.agent, self.cwd or Path.cwd()))
        yield area

    def on_mount(self) -> None:
        self._ticker = self.set_interval(1, self._tick, pause=True)
        self.output.anchor()
        self.relabel()
        self._note(tr(self, "terminal.waiting", name=self.session.title))

    async def on_unmount(self) -> None:
        """Painel removido ou app fechando: nenhum processo fica para trás."""
        self._retire_live()
        if self._live_stops:
            await asyncio.wait(self._live_stops)

    def relabel(self) -> None:
        self.header.relabel()
        self.prompt_input.set_placeholder(tr(self, "terminal.placeholder", name=self.session.title))
        for bar in self.query(CopyBar):
            bar.relabel()
        self.activity.refresh()
        self.suggestions.sync()

    @property
    def suggestions(self) -> Suggestions:
        return self.query_one(Suggestions)

    @property
    def activity(self) -> ActivityLine:
        return self.query_one(ActivityLine)

    @property
    def header(self) -> SessionHeader:
        return self.query_one(SessionHeader)

    @property
    def output(self) -> OutputView:
        return self.query_one("#output", OutputView)

    @property
    def prompt_input(self) -> PromptArea:
        return self.query_one("#prompt", PromptArea)

    def plain_text(self) -> str:
        return "\n".join(self.transcript)

    def recolor(self) -> None:
        """Aplica a cor de resposta atual ao que já está na tela."""
        for reply in self.query(".response"):
            reply.styles.color = response_color_of(self)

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
        self.suggestions.sync()

    @on(TextArea.Changed, "#prompt")
    @on(TextArea.SelectionChanged, "#prompt")
    def _sync_suggestions(self) -> None:
        self.suggestions.sync()

    def focus_input(self) -> None:
        """Entra no modo INSERT."""
        self.prompt_input.focus()

    def focus_output(self) -> None:
        """Modo NORMAL: foco na saída (atalhos de uma tecla liberados)."""
        self.output.focus()

    # ---------- saída ----------

    def _mount(self, widget: Widget, plain: str) -> None:
        self.transcript.append(plain)
        self._show(widget)

    def _show(self, widget: Widget, after: Widget | None = None) -> None:
        # Com o painel sendo removido, a tarefa ainda termina, mas a saída já não existe. Com o app saindo
        # (`is_attached` falso) ela existe, mas o Textual recusa novos widgets.
        if self.is_attached and self.query("#output"):
            self.output.mount(widget, after=after)

    def _note(self, text: str, style: str = TOKENS["text-muted"]) -> None:
        self._mount(Static(Text(text, style=style), classes="note"), text)

    def _show_task(self, text: str) -> None:
        """A tarefa inteira, em pedaços: o Textual só desenha os que estão à vista."""
        self.transcript.append(f"❯ {text}")
        lines = text.split("\n")
        for start in range(0, len(lines), TASK_CHUNK):
            body = ("\n".join(lines[start:start + TASK_CHUNK]), f"bold {TOKENS['text']}")
            prefix = [("❯ ", f"bold {accent_of(self)}")] if start == 0 else []
            part = Static(Text.assemble(*prefix, body), classes="task")
            if start:
                part.styles.margin = 0
            self._show(part)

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

    # ---------- atividade (passos do agente) ----------

    def _start_activity(self) -> None:
        self.activity.start()
        self._ticker.resume()

    def _stop_activity(self) -> None:
        """Esconde a linha viva, a não ser que outra vez (a mensagem ou uma extra) siga em curso."""
        if not self.session.is_busy and self._extra is None:
            for line in self.query(ActivityLine):  # vazio com o painel já desmontado
                line.stop()

    def _tick(self) -> None:
        if self._live is not None and not self._live.running and not self.session.is_busy:
            self._settle_steps()  # morreu fora de uma mensagem: ninguém mais avisaria
            self._close_extra()
        if self.activity.display:
            self.activity.refresh()
        elif not self._active_steps:
            self._ticker.pause()

    def _add_step(self, step: Step) -> None:
        key = step.id or f"#{len(self._steps)}"  # sem id não há como casar o resultado
        if key in self._steps:
            return
        parent = self._steps.get(step.parent)
        depth = parent[0].depth + 1 if parent else int(bool(step.parent))
        line = StepLine(step, depth, parent[0].step.target if parent else "")
        self._steps[key] = (line, len(self.transcript))
        self._active_steps[key] = step
        self._mount(line, line.plain())
        self._ticker.resume()
        self._show_activity()

    def _finish_step(self, key: str, state: StepState, detail: str = "") -> None:
        if key not in self._steps:
            return
        line, slot = self._steps[key]
        line.step.state, line.step.detail = state, detail
        self._active_steps.pop(key, None)
        line.refresh()
        self.transcript[slot] = line.plain()
        self._show_activity()

    def _show_activity(self) -> None:
        for line in self.query(ActivityLine):
            line.show_step(next(reversed(self._active_steps.values()), None))

    def _settle_steps(self, parent: str | None = None, *, turn_end: bool = False) -> None:
        """Passos cujo resultado não virá mais: os de um subagente, os da vez ou todos."""
        for key, step in list(self._active_steps.items()):
            owners = self._owners(step)
            if parent is not None and parent not in owners:
                continue
            if turn_end and self._background & owners:
                continue
            self._finish_step(key, StepState.STOPPED)

    def _owners(self, step: Step) -> set[str]:
        owners: set[str] = set()
        while step.parent and step.parent not in owners:
            owners.add(step.parent)
            if step.parent not in self._steps:
                break
            step = self._steps[step.parent][0].step
        return owners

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
        self._retire_live()
        self.spec = spec
        self.session.agent = spec.name
        self.session.agent_session = str(uuid4())
        self.session.runs = 0
        self.header.relabel()
        self._note(tr(self, "terminal.agent_changed", agent=spec.name))
        self.post_message(self.StatusChanged(self.session))

    async def send(self, text: str) -> bool:
        """Envia `text`, sem mudar nada nele, como tarefa ao agente e transmite a saída."""
        if not text.strip():
            return False
        if self.session.is_busy:
            self.notify(tr(self, "notify.busy"))
            return False
        self.session.messages.append(Message(Role.USER, text))
        self._show_task(text)
        self._run(text)
        return True

    @on(PromptArea.Submitted, "#prompt")
    async def _on_submit(self, event: PromptArea.Submitted) -> None:
        event.stop()
        if command := parse_local(event.value):
            event.area.set_text("")
            self.post_message(self.LocalCommand(*command))
        elif await self.send(event.value):
            event.area.set_text("")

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
            "ponytail": self.ponytail(self.spec.name) if self.ponytail else "",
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
        self._set_status(SessionStatus.RUNNING)
        message = Message(Role.AGENT, "")
        session.messages.append(message)
        reply = Reply(self, message)
        final = SessionStatus.ERROR
        previous, stopped = session.result, False
        try:
            run = self._run_live if self.spec.live_args else self._run_once
            if await run(prompt, reply, first_run):
                final = SessionStatus.READY
        except AgentNotFound:
            self._error(tr(self, "terminal.not_found", agent=session.agent))
        except AgentError as exc:
            # A mensagem pode citar o prompt inteiro (argumento recusado num `.cmd`).
            reason = str(exc)
            self._error(f"✕ {reason if len(reason) <= MAX_ERROR else reason[:MAX_ERROR] + '…'}")
            # O agente não subiu (ex.: texto maior que a linha de comando aceita): o pedido volta ao campo.
            for field in self.query(PromptArea):
                if not field.text:
                    field.set_text(prompt)
        except asyncio.CancelledError:
            final, stopped = SessionStatus.READY, True
            self._error(tr(self, "terminal.stopped"))
            self._retire_live()
            raise
        finally:
            self._live_reply = None
            reply.close()
            ok = final is SessionStatus.READY
            if stopped or session.result is previous or ok != (session.result.status == "ok"):
                # CLI sem stream-json, vez interrompida ou processo que morreu sem `result`.
                text = message.content.strip() or ("" if ok else self.transcript[-1])
                session.result = TurnResult("stopped" if stopped else "ok" if ok else "error", text)
            if session.result.status == "limit":
                final = SessionStatus.PAUSED
            self._set_status(final)
            self._stop_activity()
            if self._next_agent is not None and self.session.id in self.app.sessions:
                self.set_agent(self._next_agent)

    def _compose_message(self, prompt: str) -> tuple[str, dict[str, str]]:
        rules = self._pending_rules()
        return with_rule(rules.get("rule", ""), prompt, rules.get("saver", ""), rules.get("ponytail", "")), rules

    def _mark_rules_sent(self, rules: dict[str, str]) -> None:
        """Só após uma tarefa concluída: com falha ou cancelamento, a próxima leva as regras de novo."""
        self._rules_sent.update({kind: (self.session.agent_session, text) for kind, text in rules.items()})

    async def _run_once(self, prompt: str, reply: Reply, first_run: bool) -> bool:
        """Um processo por tarefa: o fim da vez é o fim do processo."""
        session = self.session
        message, rules = self._compose_message(prompt)
        run = {"session": session.agent_session, "first_run": first_run, "autonomous": self.autonomous,
               "guided": self.rule is not None, "options": self.options}
        argv = self.spec.argv(message, **run)
        self._note(tr(self, "terminal.starting", agent=session.agent))
        # Com `prompt_via == "arg"` a linha de comando leva a mensagem: a tela mostra só o pedido.
        self._note(f"$ {display_command(self.spec.argv(prompt, **run))}")
        proc = AgentProcess(argv, cwd=self.cwd, env=self.env)
        try:
            await proc.start()
            if self.spec.prompt_via == "stdin":
                await proc.send(message)
            await proc.close_stdin()  # sempre: com o stdin aberto, um CLI que pede confirmação trava
            async for line in proc.lines():
                reply.add(line)
            code = await proc.wait()
        finally:
            await proc.stop()
        if code != 0:
            self._error(tr(self, "terminal.exit_error", agent=session.agent, code=code))
            return False
        self._mark_rules_sent(rules)
        self._note(tr(self, "terminal.exit_ok", agent=session.agent), TOKENS["text"])
        return True

    # ---------- processo vivo (stream-json) ----------

    async def _run_live(self, prompt: str, reply: Reply, first_run: bool) -> bool:
        """Manda a mensagem ao processo da sessão, subindo-o se preciso; a vez acaba no `result`."""
        session = self.session
        self._start_activity()
        # A conversa existe se o agente já a confirmou. Parada ou falha muito cedo deixa dúvida, e o
        # CLI recusa tanto `--resume` do que não existe quanto `--session-id` repetido: aí, na
        # recusa (o processo sai sem começar a vez), vale uma tentativa do outro jeito.
        resume = self._conversation == session.agent_session
        seed = await self.seed(self.spec) if self.seed and first_run and not resume else None
        turn, rules = await self._live_turn(prompt, resume, reply, seed)
        if seed is not None and self._refused(turn):  # a semente sumiu: começa do jeito comum
            self.forget_seed(seed)
            await self._stop_live()
            turn, rules = await self._live_turn(prompt, resume, reply)
        if not turn.started and not first_run and self._refused(turn):
            lines, self._raw_lines = self._raw_lines or [], []
            if resume:  # o agente perdeu a conversa: começa outra, com as regras de novo
                self._conversation = ""
                self._rules_sent.clear()
            await self._stop_live()
            retry, retry_rules = await self._live_turn(prompt, not resume, reply)
            if retry.started or not self._refused(retry):
                turn, rules = retry, retry_rules
                lines = lines if resume else []  # só a perda da conversa interessa ao usuário
            else:
                self._raw_lines = []  # o primeiro erro é o que explica a falha
            for line in lines:
                self._note(line)
        self._flush_raw_lines()
        result = turn.result
        if result is None:
            live = self._live
            await self._stop_live()
            code = live.returncode if live is not None else None
            self._error(tr(self, "terminal.exit_error", agent=session.agent, code=code))
            return False
        text = result_text(result)
        if result.get("is_error"):
            shown = reply.message.content.strip()
            if not text.strip() or text.strip() not in shown:
                self._error(f"✕ {text.strip() or result.get('subtype') or 'error'}")
            return False
        if not reply.message.content.strip():
            reply.add_block(text)  # comandos locais do CLI (`/cost`) só respondem no `result`
        self._mark_rules_sent(rules)
        return True

    @staticmethod
    def _refused(turn: Turn) -> bool:
        return not turn.started and (turn.result is None or bool(turn.result.get("is_error")))

    async def _live_turn(self, prompt: str, resume: bool, reply: Reply,
                         seed: Seed | None = None) -> tuple[Turn, dict[str, str]]:
        """Envia a mensagem e espera o fim da vez, reaproveitando o processo quando dá."""
        session = self.session
        self._live_reply = reply
        if not resume:
            self._forked = session.agent_session if seed else ""
        forked = self._forked == session.agent_session
        run = {"session": session.agent_session, "autonomous": self.autonomous, "guided": self.rule is not None,
               "options": self.fork_options if forked else self.options}
        key = self.spec.argv("", first_run=False, **run)
        if self._live is not None and (not self._live.running or self._live_key != key):
            await self._stop_live()
        reused = self._live is not None
        if self._live is None:
            if self._live_stops:  # o processo parado ainda pode estar gravando a conversa
                await asyncio.wait(self._live_stops)
            argv = self.spec.argv("", first_run=not resume, seed=seed.id if seed else "", **run)
            if not resume:
                self._spent = seed.cost if seed else 0.0  # o custo da semente vem somado, mas não é desta sessão
            self._note(tr(self, "terminal.starting", agent=session.agent))
            self._note(f"$ {display_command(argv)}")
            self._raw_lines = []
            self._live_key = key
            live = self._live = LiveAgent(argv, cwd=self.cwd, env=self.env,
                                          on_event=self._on_agent_event, on_text=self._on_agent_text)
            await live.start()
        message, rules = self._compose_message(prompt)
        turn = await self._live.send(message)
        await turn.wait()
        if self._refused(turn):
            if reused:  # o processo morreu parado, antes de ler a mensagem: ela vai para um novo
                await self._stop_live()
                return await self._live_turn(prompt, resume, reply, seed)
            await self._stop_live(keep=True)  # junta o que o CLI ainda tinha a dizer no stderr
        return turn, rules

    def _on_agent_event(self, event: Event, turn: Turn | None) -> None:
        """Ponto único de tratamento dos eventos JSON do agente, na ordem em que chegam.

        `turn` é a vez da mensagem em curso, ou None numa vez que o agente começou sozinho
        (ex.: um comando em segundo plano terminou), mostrada como resposta à parte.
        Tipos desconhecidos são ignorados.
        """
        if turn is not None and turn.started:
            self._conversation = self.session.agent_session
            self._flush_raw_lines()
            self._close_extra()
        kind = event.get("type")
        if kind == "assistant":
            for item in assistant_items(event, self._roots):
                # Subagente em segundo plano trabalha fora das vezes: não abre uma resposta.
                reply = (self._live_reply if turn is not None
                         else self._extra if parent_id(event) else self._extra_reply())
                if isinstance(item, Step):
                    for shown in (self._live_reply, self._extra):
                        if shown is not None:
                            shown.split()
                    self._add_step(item)
                elif reply is not None:
                    reply.add_block(item)
        elif kind == "user":
            for outcome in tool_outcomes(event):
                self._finish_step(outcome.id, StepState.OK if outcome.ok else StepState.ERROR, outcome.detail)
                if outcome.background:
                    self._background.add(outcome.id)
                else:
                    self._settle_steps(outcome.id)
        elif kind == "rate_limit_event":
            self._limit.feed(event)
        elif kind == "system":
            if agent := finished_agent(event):
                self._background.discard(agent)
                self._settle_steps(agent)
        elif kind == "result":
            self._settle_steps(turn_end=True)
            self.session.result = self._read_result(event)
            if turn is None:
                self._close_extra()
                self.post_message(self.StatusChanged(self.session))  # há resultado novo fora de uma vez
            else:
                self._live_reply = None  # o que vier agora já é de outra vez

    def _read_result(self, event: Event) -> TurnResult:
        text, usage, denied = result_text(event), read_usage(event), read_denied(event)
        self._count(usage, event.get("total_cost_usd"))
        if denied and self.rule is None:  # o Orquestrador só lê e coordena: recusar é o esperado
            self._error(tr(self, "terminal.denied", tools=denied))
        if not event.get("is_error"):
            self._limit.clear()
            return TurnResult("ok", text, usage, denied=denied)
        if self._limit.hit(text):
            return TurnResult("limit", text, usage, self._limit.resets_at(text), denied)
        return TurnResult("error", text, usage, denied=denied)

    def _count(self, usage: Mapping[str, int], total: object) -> None:
        self.session.usage.update(usage)
        if type(total) in (int, float) and total > 0:
            # Menor que antes = o agente recomeçou a conta.
            self.session.cost += total - self._spent if total >= self._spent else total
            self._spent = total
            self.header.relabel()

    def resume_text(self) -> str:
        """O que mandar para retomar depois do limite: sem conversa no agente, o próprio pedido."""
        if self._conversation == self.session.agent_session:
            return tr(self, "limit.continue")
        return next(m.content for m in reversed(self.session.messages) if m.role is Role.USER)

    def _on_agent_text(self, line: str) -> None:
        """Linha que não é JSON (stderr, avisos do CLI)."""
        if self._raw_lines is not None:
            self._raw_lines.append(line)
        else:
            self._note(Text.from_ansi(line).plain)

    def _flush_raw_lines(self) -> None:
        lines, self._raw_lines = self._raw_lines or [], None
        for line in lines:
            self._note(Text.from_ansi(line).plain)

    def _extra_reply(self) -> Reply:
        if self._extra is None:
            message = Message(Role.AGENT, "")
            messages = self.session.messages
            # Com uma mensagem na fila, entra antes dela: `last_reply()` segue sendo a resposta certa.
            messages.insert(len(messages) - 2 if self._live_reply is not None else len(messages), message)
            self._extra = Reply(self, message)
            self._start_activity()
        return self._extra

    def _close_extra(self) -> None:
        extra, self._extra = self._extra, None
        if extra is not None:
            extra.close()
            self._stop_activity()

    async def _stop_live(self, *, keep: bool = False) -> None:
        live = self._live
        if live is None:
            return
        await live.stop()
        self._settle_steps()
        if not keep:
            self._live = None
            self._close_extra()

    def _retire_live(self) -> None:
        """Encerra o processo fora do worker, que pode estar sendo cancelado; `on_unmount` espera."""
        live, self._live = self._live, None
        self._raw_lines = None
        if live is None:
            return
        live.mute()
        self._settle_steps()
        self._close_extra()
        task = asyncio.create_task(live.stop())
        self._live_stops.add(task)
        task.add_done_callback(self._live_stops.discard)
