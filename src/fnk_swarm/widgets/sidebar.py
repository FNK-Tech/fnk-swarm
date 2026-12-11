"""Sidebar: seções INSTANCES (agentes) e CHATS (conversas de IA) com status."""

from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widgets import Label, ListItem, ListView

from fnk_swarm.core.models import Session, SessionKind, SessionStatus

STATUS_GLYPH = {
    SessionStatus.IDLE: ("○", "IDLE"),
    SessionStatus.RUNNING: ("●", "RUNNING"),
    SessionStatus.READY: ("●", "READY"),
    SessionStatus.ERROR: ("✕", "ERROR"),
}

_SECTION = {SessionKind.AGENT: "agents", SessionKind.CHAT: "chats"}


def item_id(session_id: str) -> str:
    return f"item-{session_id}"


class SessionItem(ListItem):
    def __init__(self, session: Session) -> None:
        super().__init__(id=item_id(session.id))
        self.session = session

    def compose(self) -> ComposeResult:
        with Horizontal():
            yield Label("▌", classes="marker")
            yield Label(self.session.title, classes="session-title")
            yield Label(classes="status status-long")
            yield Label(classes="status status-short")

    def on_mount(self) -> None:
        self.refresh_status()

    def refresh_status(self) -> None:
        status = self.session.status
        glyph, word = STATUS_GLYPH[status]
        self.query_one(".status-long", Label).update(f"{glyph} {word}")
        self.query_one(".status-short", Label).update(glyph)
        for s in SessionStatus:
            self.set_class(s is status, f"-{s.value}")
        self.query_one(".session-title", Label).update(self.session.title)


class Sidebar(Vertical):
    class SessionSelected(Message):
        def __init__(self, session_id: str) -> None:
            super().__init__()
            self.session_id = session_id

    def compose(self) -> ComposeResult:
        yield Label("INSTANCES", id="agents-badge", classes="section-badge")
        yield ListView(id="agents-list")
        yield Label("none · press a", id="agents-hint", classes="empty-hint")
        yield Label("CHATS", id="chats-badge", classes="section-badge")
        yield ListView(id="chats-list")
        yield Label("none · press n", id="chats-hint", classes="empty-hint")

    def on_mount(self) -> None:
        self._refresh_hints()

    def list_for(self, kind: SessionKind) -> ListView:
        return self.query_one(f"#{_SECTION[kind]}-list", ListView)

    def _refresh_hints(self) -> None:
        for kind, name in _SECTION.items():
            lst = self.list_for(kind)
            empty = len(lst.children) == 0
            self.query_one(f"#{name}-hint").display = empty
            lst.display = not empty

    async def add_session(self, session: Session) -> None:
        await self.list_for(session.kind).append(SessionItem(session))
        self._refresh_hints()

    async def remove_session(self, session_id: str) -> None:
        for item in self.query(f"#{item_id(session_id)}"):
            await item.remove()
        self._refresh_hints()

    def update_session(self, session: Session) -> None:
        for item in self.query(f"#{item_id(session.id)}").results(SessionItem):
            item.refresh_status()

    def set_active(self, session_id: str | None) -> None:
        active_kind: SessionKind | None = None
        for item in self.query(SessionItem):
            active = item.session.id == session_id
            item.set_class(active, "-active")
            if active:
                active_kind = item.session.kind
                lst = item.parent
                if isinstance(lst, ListView):
                    lst.index = lst.children.index(item)
        for kind, name in _SECTION.items():
            self.query_one(f"#{name}-badge").set_class(kind is active_kind, "-active")

    def focus_session(self, session: Session | None) -> None:
        kind = session.kind if session else SessionKind.AGENT
        lst = self.list_for(kind)
        if not lst.display:
            lst = self.list_for(SessionKind.CHAT)
        lst.focus()

    @on(ListView.Selected)
    def _on_selected(self, event: ListView.Selected) -> None:
        event.stop()
        if isinstance(event.item, SessionItem):
            self.post_message(self.SessionSelected(event.item.session.id))
