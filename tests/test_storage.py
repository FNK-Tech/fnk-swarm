from __future__ import annotations

from fnk_swarm.core.models import Message, Role, Session, SessionKind, SessionStatus
from fnk_swarm.core.paths import db_path
from fnk_swarm.core.storage import Storage


def test_roundtrip_sessions_and_messages(tmp_path):
    path = db_path(tmp_path / "data")
    chat = Session(title="Orquestrador ✓ açaí", kind=SessionKind.ORCHESTRATOR, status=SessionStatus.READY)
    agent = Session(title="agent-1", agent="opencode")
    with Storage(path) as store:
        store.save_session(chat)
        store.save_session(agent)
        store.add_message(chat.id, Message(Role.USER, "olá ◆"))
        store.add_message(chat.id, Message(Role.AGENT, "**oi**"))
        chat.title = "Renomeado"
        store.save_session(chat)
    assert path.is_file()

    with Storage(path) as store:
        loaded = store.load_sessions()
    assert [s.id for s in loaded] == [chat.id, agent.id]
    assert loaded[0].title == "Renomeado" and loaded[0].status is SessionStatus.IDLE
    assert [(m.role, m.content) for m in loaded[0].messages] == [(Role.USER, "olá ◆"), (Role.AGENT, "**oi**")]
    assert loaded[0].kind is SessionKind.ORCHESTRATOR and loaded[0].agent_session == chat.agent_session
    assert loaded[1].kind is SessionKind.INSTANCE and loaded[1].agent == "opencode"


def test_delete_cascades_messages(tmp_path):
    with Storage(tmp_path / "x.db") as store:
        s = Session(title="t")
        store.save_session(s)
        store.add_message(s.id, Message(Role.USER, "a"))
        store.delete_session(s.id)
        assert store.load_sessions() == []
        assert store._db.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0
