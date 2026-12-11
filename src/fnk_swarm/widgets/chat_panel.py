"""Painel de conversa: transcript com streaming de Markdown e input inferior."""

from __future__ import annotations

import asyncio

from textual import events, on, work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message as TextualMessage
from textual.widgets import Input, Label, Markdown

from fnk_swarm.core.models import Message, Role, Session, SessionKind, SessionStatus
from fnk_swarm.core.providers import Provider, ProviderError

_ROLE_LABEL = {Role.USER: "YOU", Role.ASSISTANT: "ASSISTANT", Role.SYSTEM: "SYSTEM"}
INTERRUPTED = "\n\n*[interrupted]*"


class MessageView(Vertical):
    def __init__(self, message: Message, author: str | None = None) -> None:
        super().__init__(classes=f"-{message.role.value}")
        self.message = message
        self.author = author or _ROLE_LABEL[message.role]

    def compose(self) -> ComposeResult:
        yield Label(self.author, classes="role")
        yield Markdown(self.message.content)

    @property
    def markdown(self) -> Markdown:
        return self.query_one(Markdown)

    def mark_error(self, text: str) -> None:
        self.add_class("-error")
        self.query_one(".role", Label).update(f"{self.author} · ERROR: {text}")


class SessionHeader(Horizontal):
    """Barra discreta no topo do Preview / Chat: sessão, provider/modelo e modo do teclado."""

    def __init__(self, session: Session, provider: Provider) -> None:
        super().__init__(classes="session-header")
        self.session = session
        self.provider = provider

    def compose(self) -> ComposeResult:
        yield Label(id="session-info")
        yield Label("NORMAL", id="mode-badge", classes="-normal")

    def on_mount(self) -> None:
        self.refresh_info()

    def refresh_info(self) -> None:
        model = self.session.model or self.provider.models[0]
        hint = "  (press 'm' to switch model)" if len(self.provider.models) > 1 else ""
        self.query_one("#session-info", Label).update(
            f"{self.session.title}  •  Provider: {self.provider.name} / {model}{hint}"
        )

    def set_insert(self, insert: bool) -> None:
        badge = self.query_one("#mode-badge", Label)
        badge.update("INSERT" if insert else "NORMAL")
        badge.set_class(insert, "-insert")
        badge.set_class(not insert, "-normal")


class ChatPanel(Vertical):
    """Uma sessão (chat ou agente). Publica StatusChanged para a sidebar e o app."""

    class StatusChanged(TextualMessage):
        def __init__(self, session: Session) -> None:
            super().__init__()
            self.session = session

    def __init__(self, session: Session, provider: Provider) -> None:
        super().__init__(id=f"panel-{session.id}")
        self.session = session
        self.provider = provider

    def compose(self) -> ComposeResult:
        yield SessionHeader(self.session, self.provider)
        with VerticalScroll(id="transcript"):
            for message in self.session.messages:
                yield MessageView(message, self._author(message.role))
        if self.session.kind is SessionKind.AGENT:
            placeholder = f"Task for {self.session.title}…  Enter send · Esc back"
        else:
            placeholder = "Message…  Enter send · Esc back · /error simulates a failure"
        yield Input(placeholder=placeholder, id="prompt")

    def on_mount(self) -> None:
        self.query_one("#transcript", VerticalScroll).anchor()

    @property
    def header(self) -> SessionHeader:
        return self.query_one(SessionHeader)

    @property
    def insert_mode(self) -> bool:
        return self.query_one("#prompt", Input).has_focus

    def on_descendant_focus(self, event: events.DescendantFocus) -> None:
        self.header.set_insert(self.insert_mode)

    def on_descendant_blur(self, event: events.DescendantBlur) -> None:
        self.header.set_insert(False)

    def switch_model(self) -> str:
        """Avança para o próximo modelo do provider; vale a partir da próxima resposta."""
        models = self.provider.models
        current = self.session.model or models[0]
        self.session.model = models[(models.index(current) + 1) % len(models)]
        self.header.refresh_info()
        return self.session.model

    def focus_input(self) -> None:
        self.query_one("#prompt", Input).focus()

    def _author(self, role: Role) -> str:
        if role is Role.ASSISTANT:
            if self.session.kind is SessionKind.AGENT:
                return self.session.title.upper()
            return f"ASSISTANT · {self.provider.name}"
        return _ROLE_LABEL[role]

    def _set_status(self, status: SessionStatus) -> None:
        self.session.status = status
        self.post_message(self.StatusChanged(self.session))

    async def _append(self, message: Message) -> MessageView:
        self.session.messages.append(message)
        view = MessageView(message, self._author(message.role))
        await self.query_one("#transcript", VerticalScroll).mount(view)
        return view

    async def send(self, text: str) -> bool:
        """Envia `text` como mensagem do usuário e inicia a resposta em streaming."""
        text = text.strip()
        if not text:
            return False
        if self.session.is_busy:
            self.notify("Wait for the reply or press Esc to interrupt it.")
            return False
        await self._append(Message(Role.USER, text))
        self._stream_reply()
        return True

    @on(Input.Submitted, "#prompt")
    async def _on_submit(self, event: Input.Submitted) -> None:
        event.stop()
        if await self.send(event.value):
            event.input.clear()

    def cancel_stream(self) -> bool:
        if not self.session.is_busy:
            return False
        self.workers.cancel_group(self, "stream")
        return True

    @work(exclusive=True, group="stream")
    async def _stream_reply(self) -> None:
        history = self.session.history()
        self._set_status(SessionStatus.RUNNING)
        reply = Message(Role.ASSISTANT, "")
        view = await self._append(reply)
        stream = Markdown.get_stream(view.markdown)
        final = SessionStatus.READY
        try:
            async for chunk in self.provider.stream(history, model=self.session.model or None):
                reply.content += chunk
                await stream.write(chunk)
        except ProviderError as exc:
            final = SessionStatus.ERROR
            view.mark_error(str(exc))
        except asyncio.CancelledError:
            reply.content += INTERRUPTED
            await stream.write(INTERRUPTED)
            raise
        finally:
            await stream.stop()
            self._set_status(final)
