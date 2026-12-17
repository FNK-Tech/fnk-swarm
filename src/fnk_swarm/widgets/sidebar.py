"""Sidebar: ORCHESTRATOR (fixado no topo, quando existe) e INSTANCES (agentes CLI em paralelo).

Textos vêm do i18n; o corte de texto longo/CJK é do Textual (`nowrap` + `ellipsis` no TCSS).
"""

from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widgets import Label, ListItem, ListView

from fnk_swarm.core.models import Session, SessionKind, SessionStatus
from fnk_swarm.widgets._tr import tr

STATUS_GLYPH = {
    SessionStatus.IDLE: "○",
    SessionStatus.RUNNING: "●",
    SessionStatus.READY: "●",
    SessionStatus.PAUSED: "‖",
    SessionStatus.ERROR: "✕",
}

_SECTION = {SessionKind.ORCHESTRATOR: "orchestrator", SessionKind.INSTANCE: "instances"}


def item_id(session_id: str) -> str:
    return f"item-{session_id}"


class SessionItem(ListItem):
    def __init__(self, session: Session) -> None:
        super().__init__(id=item_id(session.id))
        self.session = session

    def compose(self) -> ComposeResult:
        with Horizontal():
            yield Label("▌", classes="marker")
            yield Label(self.session.label, markup=False, classes="session-title")
            yield Label(classes="status status-long")
            yield Label(classes="status status-short")

    def on_mount(self) -> None:
        self.refresh_status()

    def refresh_status(self) -> None:
        status = self.session.status
        glyph = STATUS_GLYPH[status]
        self.query_one(".status-long", Label).update(f"{glyph} {tr(self, f'status.{status.value}')}")
        self.query_one(".status-short", Label).update(glyph)
        for s in SessionStatus:
            self.set_class(s is status, f"-{s.value}")
        self.query_one(".session-title", Label).update(self.session.label)


class Sidebar(Vertical):
    class SessionSelected(Message):
        def __init__(self, session_id: str) -> None:
            super().__init__()
            self.session_id = session_id

    def compose(self) -> ComposeResult:
        yield Label(id="orchestrator-badge", classes="section-badge")
        yield ListView(id="orchestrator-list")
        yield Label(id="instances-badge", classes="section-badge")
        yield ListView(id="instances-list")
        yield Label(id="instances-hint", classes="empty-hint")

    def on_mount(self) -> None:
        self.relabel()

    def relabel(self) -> None:
        """Reaplica os textos no idioma atual (chamado ao trocar de idioma)."""
        self.query_one("#orchestrator-badge", Label).update(tr(self, "sidebar.orchestrator"))
        self.query_one("#instances-badge", Label).update(tr(self, "sidebar.instances"))
        self.query_one("#instances-hint", Label).update(tr(self, "sidebar.empty"))
        for item in self.query(SessionItem):
            item.refresh_status()
        self._refresh_sections()

    def list_for(self, kind: SessionKind) -> ListView:
        return self.query_one(f"#{_SECTION[kind]}-list", ListView)

    def _refresh_sections(self) -> None:
        orchestrator = self.list_for(SessionKind.ORCHESTRATOR)
        has_orchestrator = len(orchestrator.children) > 0
        orchestrator.display = has_orchestrator
        self.query_one("#orchestrator-badge").display = has_orchestrator
        instances = self.list_for(SessionKind.INSTANCE)
        empty = len(instances.children) == 0
        instances.display = not empty
        self.query_one("#instances-hint").display = empty

    async def add_session(self, session: Session) -> None:
        """Entra na posição do número: a lista fica sempre crescente de cima para baixo."""
        lst = self.list_for(session.kind)
        highlighted = lst.highlighted_child
        after = next((item for item in lst.children if isinstance(item, SessionItem)
                      and (item.session.number or 0) > (session.number or 0)), None)
        await lst.mount(SessionItem(session), before=after)
        self._keep_highlight(lst, highlighted)
        self._refresh_sections()

    async def remove_session(self, session_id: str) -> None:
        for item in self.query(f"#{item_id(session_id)}"):
            lst = item.parent
            highlighted = lst.highlighted_child if isinstance(lst, ListView) else None
            await item.remove()
            if isinstance(lst, ListView) and highlighted is not item:
                self._keep_highlight(lst, highlighted)
        self._refresh_sections()

    @staticmethod
    def _keep_highlight(lst: ListView, item: ListItem | None) -> None:
        """O destaque do ListView é um índice: refaz quando um item entra ou sai acima dele."""
        if item is not None and item in lst.children:
            lst.index = lst.children.index(item)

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

    def highlighted_session(self) -> Session | None:
        """Item destacado na lista com foco (navegação por setas), se o foco está na sidebar."""
        focused = self.app.focused
        if isinstance(focused, ListView) and focused in self.query(ListView):
            item = focused.highlighted_child
            if isinstance(item, SessionItem):
                return item.session
        return None

    def focus_session(self, session: Session | None) -> None:
        kind = session.kind if session else SessionKind.ORCHESTRATOR
        lst = self.list_for(kind)
        if not lst.display:
            lst = self.list_for(SessionKind.INSTANCE)
        lst.focus()

    @on(ListView.Selected)
    def _on_selected(self, event: ListView.Selected) -> None:
        event.stop()
        if isinstance(event.item, SessionItem):
            self.post_message(self.SessionSelected(event.item.session.id))
