"""Modelos de domínio: sessões de agentes CLI (Orquestrador e instâncias) e mensagens."""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4

from fnk_swarm.core.results import TurnResult
from fnk_swarm.core.worktree import Worktree


class SessionKind(StrEnum):
    ORCHESTRATOR = "orchestrator"  # fixado no topo da sidebar
    INSTANCE = "instance"  # agentes rodando em paralelo


class SessionStatus(StrEnum):
    IDLE = "idle"  # criada, ainda sem tarefa
    RUNNING = "running"  # processo do agente rodando
    READY = "ready"  # terminou e aguarda a próxima tarefa
    PAUSED = "paused"  # parou no limite de uso; retoma a mesma conversa quando liberar
    ERROR = "error"  # binário ausente ou saída com código != 0


class Role(StrEnum):
    USER = "user"  # tarefa enviada ao agente
    AGENT = "agent"  # saída do agente
    SYSTEM = "system"


@dataclass
class Message:
    role: Role
    content: str
    created_at: float = field(default_factory=time.time)


def instance_name(number: int) -> str:
    """Nome padrão de uma instância, igual em todos os idiomas."""
    return f"instance {number}"


@dataclass
class Session:
    title: str
    agent: str = "claude"  # nome do CLI (claude, opencode, codex, ...)
    kind: SessionKind = SessionKind.INSTANCE
    status: SessionStatus = SessionStatus.IDLE
    messages: list[Message] = field(default_factory=list)
    # Começa com letra: vira id de widget (`panel-<id>`). Único entre execuções (SQLite).
    id: str = field(default_factory=lambda: f"s{uuid4().hex[:12]}")
    # UUID da conversa no próprio agente (ex.: `claude --session-id`), para continuar o contexto.
    agent_session: str = field(default_factory=lambda: str(uuid4()))
    runs: int = 0  # quantas tarefas já foram enviadas ao agente
    # Pasta e branch próprias da instância; None = trabalha na pasta atual do app.
    worktree: Worktree | None = None
    usage: Counter[str] = field(default_factory=Counter)  # soma dos tokens de todas as vezes
    cost: float = 0.0  # em dólares, a preço de API, se o agente informa
    result: TurnResult | None = None  # fim da última vez; None durante a primeira
    model: str | None = None  # None = o padrão do CLI
    mcp: tuple[str, ...] | None = None  # None = todos os servidores MCP; () = nenhum
    light: bool = False  # contexto leve (`AgentSpec.light_args`): fixo, trocar as ferramentas perde o cache
    # Só instâncias: fixo enquanto a instância existir (`fnk-swarm delete <número>`).
    number: int | None = None

    @property
    def shows_number(self) -> bool:
        """O número precisa aparecer à parte? Não, se o título já é `instance <número>`."""
        return self.number is not None and self.title != instance_name(self.number)

    @property
    def agent_label(self) -> str:
        return f"{self.agent}/{self.model}" if self.model else self.agent

    @property
    def label(self) -> str:
        """Título com o número visível: `2 · auth-api`, ou só `instance 2`."""
        return f"{self.number} · {self.title}" if self.shows_number else self.title

    @property
    def is_busy(self) -> bool:
        return self.status is SessionStatus.RUNNING
