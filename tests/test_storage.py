from __future__ import annotations

from fnk_swarm.core.models import Message, Role, Session, SessionKind, SessionStatus
from fnk_swarm.core.paths import db_path
from fnk_swarm.core.storage import Storage


def test_roundtrip_sessions_and_messages(tmp_path):
    path = db_path(tmp_path / "data")
    chat = Session(title="Chat ✓ açaí", provider="mock", status=SessionStatus.READY)
    agent = Session(title="agent-1", kind=SessionKind.AGENT, provider="mock", model="mock-slow")
    with Storage(path) as store:
        store.save_session(chat)
        store.save_session(agent)
        store.add_message(chat.id, Message(Role.USER, "olá ◆"))
        store.add_message(chat.id, Message(Role.ASSISTANT, "**oi**"))
        chat.title = "Renomeado"
        store.save_session(chat)
    assert path.is_file()

    with Storage(path) as store:
        loaded = store.load_sessions()
    assert [s.id for s in loaded] == [chat.id, agent.id]
    assert loaded[0].title == "Renomeado" and loaded[0].status is SessionStatus.IDLE
    assert [(m.role, m.content) for m in loaded[0].messages] == [(Role.USER, "olá ◆"), (Role.ASSISTANT, "**oi**")]
    assert loaded[1].kind is SessionKind.AGENT and loaded[1].model == "mock-slow"


def test_delete_cascades_messages(tmp_path):
    with Storage(tmp_path / "x.db") as store:
        s = Session(title="t")
        store.save_session(s)
        store.add_message(s.id, Message(Role.USER, "a"))
        store.delete_session(s.id)
        assert store.load_sessions() == []
        assert store._db.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0
