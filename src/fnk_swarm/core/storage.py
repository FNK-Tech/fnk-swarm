"""Histórico local em SQLite (sessões e mensagens).

O banco fica em `paths.db_path(data_dir)`, ou seja, no diretório de dados do sistema
(platformdirs), nunca no repositório. Nunca grave chaves de API aqui.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from types import TracebackType

from fnk_swarm.core.models import Message, Role, Session, SessionKind, SessionStatus
from fnk_swarm.core.paths import ensure_data_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    kind        TEXT NOT NULL,
    agent       TEXT NOT NULL,
    agent_session TEXT NOT NULL,
    position    INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role        TEXT NOT NULL,
    content     TEXT NOT NULL,
    created_at  REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS messages_by_session ON messages(session_id, id);
"""


class Storage:
    def __init__(self, path: Path) -> None:
        ensure_data_dir(path.parent)
        self.path = path
        self._db = sqlite3.connect(path)
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript(SCHEMA)

    def __enter__(self) -> Storage:
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()

    def close(self) -> None:
        self._db.close()

    def save_session(self, session: Session) -> None:
        """Cria ou atualiza os metadados da sessão (não mexe nas mensagens)."""
        with self._db:
            position = self._db.execute(
                "SELECT COALESCE((SELECT position FROM sessions WHERE id = ?),"
                " (SELECT COALESCE(MAX(position), -1) + 1 FROM sessions))",
                (session.id,),
            ).fetchone()[0]
            self._db.execute(
                "INSERT INTO sessions (id, title, kind, agent, agent_session, position)"
                " VALUES (?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(id) DO UPDATE SET title = excluded.title, kind = excluded.kind,"
                " agent = excluded.agent, agent_session = excluded.agent_session",
                (session.id, session.title, session.kind.value, session.agent, session.agent_session,
                 position),
            )

    def add_message(self, session_id: str, message: Message) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO messages (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (session_id, message.role.value, message.content, message.created_at),
            )

    def delete_session(self, session_id: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))

    def load_sessions(self) -> list[Session]:
        """Sessões na ordem de criação, com mensagens; status volta como IDLE."""
        sessions: dict[str, Session] = {}
        for sid, title, kind, agent, agent_session in self._db.execute(
            "SELECT id, title, kind, agent, agent_session FROM sessions ORDER BY position"
        ):
            sessions[sid] = Session(
                id=sid, title=title, kind=SessionKind(kind), agent=agent, agent_session=agent_session,
                status=SessionStatus.IDLE,
            )
        for sid, role, content, created_at in self._db.execute(
            "SELECT session_id, role, content, created_at FROM messages ORDER BY id"
        ):
            if sid in sessions:
                sessions[sid].messages.append(Message(Role(role), content, created_at))
        return list(sessions.values())
