"""Modelos de domínio: sessões (chats e agentes) e mensagens."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4


class SessionKind(StrEnum):
    AGENT = "agent"
    CHAT = "chat"


class SessionStatus(StrEnum):
    IDLE = "idle"  # criada, ainda sem atividade
    RUNNING = "running"  # resposta em streaming / agente trabalhando
    READY = "ready"  # terminou e aguarda a próxima instrução
    ERROR = "error"


class Role(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


@dataclass
class Message:
    role: Role
    content: str
    created_at: float = field(default_factory=time.time)


@dataclass
class Session:
    title: str
    kind: SessionKind = SessionKind.CHAT
    provider: str = "mock"
    model: str = ""  # vazio = primeiro modelo do provider
    status: SessionStatus = SessionStatus.IDLE
    messages: list[Message] = field(default_factory=list)
    # Começa com letra: vira id de widget (`panel-<id>`). Único entre execuções (SQLite).
    id: str = field(default_factory=lambda: f"s{uuid4().hex[:12]}")

    @property
    def is_busy(self) -> bool:
        return self.status is SessionStatus.RUNNING

    def history(self) -> list[Message]:
        """Mensagens enviadas ao provider (ignora respostas vazias em andamento)."""
        return [m for m in self.messages if m.content or m.role is not Role.ASSISTANT]
