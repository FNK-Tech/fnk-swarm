"""Fila local do subcomando `fnk-swarm spawn`.

O Orquestrador (no modo autônomo) roda `fnk-swarm spawn --name X --prompt Y`; o comando
grava um JSON em `user_data_dir("fnk-swarm")/spawn-queue/` e o TUI aberto consome a fila
a cada segundo, criando a instância. Arquivo + `Path.replace` atômico: funciona igual em
Linux, Windows e macOS, sem sockets nem sinais.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass
from itertools import count
from pathlib import Path
from uuid import uuid4

from fnk_swarm.core.paths import ensure_data_dir, spawn_queue_dir

MAX_PER_DRAIN = 16
# No Windows o relógio tem resolução grossa (pedidos seguidos podem ter o mesmo time_ns):
# o número de sequência garante a ordem dentro de um processo.
_SEQUENCE = count()


@dataclass(frozen=True)
class SpawnRequest:
    name: str
    prompt: str
    agent: str | None = None  # None = agente padrão das configurações
    created_at: float = 0.0

    @classmethod
    def from_dict(cls, raw: object) -> SpawnRequest | None:
        if not isinstance(raw, dict):
            return None
        name, prompt, agent = raw.get("name"), raw.get("prompt"), raw.get("agent")
        if not (isinstance(name, str) and name.strip() and isinstance(prompt, str) and prompt.strip()):
            return None
        return cls(
            name=name.strip()[:64],
            prompt=prompt.strip(),
            agent=agent.strip() if isinstance(agent, str) and agent.strip() else None,
            created_at=float(raw.get("created_at") or 0.0),
        )


def enqueue(data_dir: Path, name: str, prompt: str, agent: str | None = None) -> Path:
    request = SpawnRequest.from_dict({"name": name, "prompt": prompt, "agent": agent})
    if request is None:
        raise ValueError("spawn precisa de --name e --prompt não vazios")
    queue = ensure_data_dir(spawn_queue_dir(data_dir))
    stem = f"{time.time_ns():020d}-{os.getpid():08d}-{next(_SEQUENCE):08d}-{uuid4().hex[:8]}"
    tmp = queue / f"{stem}.tmp"
    final = queue / f"{stem}.json"
    data = {**asdict(request), "created_at": time.time()}
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(final)
    return final


def drain(data_dir: Path, limit: int = MAX_PER_DRAIN) -> list[SpawnRequest]:
    """Lê e remove até `limit` pedidos, do mais antigo ao mais novo. Arquivos inválidos são descartados."""
    queue = spawn_queue_dir(data_dir)
    if not queue.is_dir():
        return []
    out: list[SpawnRequest] = []
    for path in sorted(queue.glob("*.json"))[:limit]:
        try:
            request = SpawnRequest.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            request = None
        try:
            path.unlink()
        except OSError:
            continue  # outro leitor já pegou
        if request:
            out.append(request)
    return out
