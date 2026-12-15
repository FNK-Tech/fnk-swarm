"""Fila local dos subcomandos `fnk-swarm new`, `delete` e `spawn`.

O Orquestrador (no modo autônomo) roda `fnk-swarm new --name X --prompt Y`; o comando grava um
JSON em `user_data_dir("fnk-swarm")/spawn-queue/` e o TUI aberto consome a fila a cada segundo,
na ordem. `type` diz o pedido: `new`, `delete` ou `spawn` (ausente = `spawn`, o formato antigo). Arquivo + `Path.replace` atômico: funciona igual em
Linux, Windows e macOS, sem sockets nem sinais.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import count
from pathlib import Path
from uuid import uuid4

from fnk_swarm.core.paths import ensure_data_dir, spawn_queue_dir

MAX_PER_DRAIN = 16
# No Windows o relógio tem resolução grossa (pedidos seguidos podem ter o mesmo time_ns):
# o número de sequência garante a ordem dentro de um processo.
_SEQUENCE = count()


NAME_MAX = 64


@dataclass(frozen=True)
class SpawnRequest:
    """Criar uma instância (`new` e `spawn`)."""

    name: str | None = None  # None = `instance N`
    prompt: str | None = None  # None = criada parada
    agent: str | None = None  # None = agente padrão das configurações
    worktree: bool = True  # False = trabalha na pasta atual


@dataclass(frozen=True)
class DeleteRequest:
    """Apagar instâncias pelo número, resolvido só quando o TUI processa o pedido."""

    numbers: tuple[int, ...]


Request = SpawnRequest | DeleteRequest


def _text(raw: dict, key: str) -> str | None:
    """Texto opcional: ausente/null -> None; vazio ou de outro tipo -> ValueError."""
    value = raw.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"--{key} must be a non-empty text")
    value.encode("utf-8")  # surrogate solto: UnicodeEncodeError (é um ValueError)
    return value.strip()


def parse(raw: object) -> Request:
    """Valida o JSON de um pedido; inválido -> ValueError."""
    if not isinstance(raw, dict):
        raise ValueError("request must be a JSON object")
    kind = raw.get("type", "spawn")
    if kind == "delete":
        numbers = raw.get("numbers")
        if not isinstance(numbers, list) or not numbers or not all(type(n) is int and n > 0 for n in numbers):
            raise ValueError("delete needs instance numbers (1, 2, 3...)")
        return DeleteRequest(tuple(dict.fromkeys(numbers)))
    if kind not in ("new", "spawn"):
        raise ValueError(f"unknown request type: {kind!r}")
    name, prompt = _text(raw, "name"), _text(raw, "prompt")
    if kind == "spawn" and (name is None or prompt is None):
        raise ValueError("spawn needs non-empty --name and --prompt")
    worktree = raw.get("worktree", True)
    if not isinstance(worktree, bool):
        raise ValueError("worktree must be true or false")
    if name is not None:
        name = " ".join(name.split())[:NAME_MAX].strip()  # uma linha só: vai na sidebar e na regra
    return SpawnRequest(name, prompt, _text(raw, "agent"), worktree)


def _write(data_dir: Path, data: dict[str, object]) -> Path:
    parse(data)
    queue = ensure_data_dir(spawn_queue_dir(data_dir))
    stem = f"{time.time_ns():020d}-{os.getpid():08d}-{next(_SEQUENCE):08d}-{uuid4().hex[:8]}"
    tmp = queue / f"{stem}.tmp"
    final = queue / f"{stem}.json"
    tmp.write_text(json.dumps({**data, "created_at": time.time()}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(final)
    return final


def enqueue(data_dir: Path, name: str, prompt: str, agent: str | None = None) -> Path:
    """`fnk-swarm spawn`: nome e prompt obrigatórios."""
    return _write(data_dir, {"type": "spawn", "name": name, "prompt": prompt, "agent": agent or None})


def enqueue_new(data_dir: Path, *, name: str | None = None, prompt: str | None = None,
                agent: str | None = None, worktree: bool = True) -> Path:
    return _write(data_dir, {"type": "new", "name": name, "prompt": prompt, "agent": agent,
                             "worktree": worktree})


def enqueue_delete(data_dir: Path, numbers: Sequence[int]) -> Path:
    return _write(data_dir, {"type": "delete", "numbers": list(numbers)})


def drain(data_dir: Path, limit: int = MAX_PER_DRAIN) -> list[Request]:
    """Lê e remove até `limit` pedidos, do mais antigo ao mais novo. Arquivos inválidos são descartados."""
    queue = spawn_queue_dir(data_dir)
    if not queue.is_dir():
        return []
    out: list[Request] = []
    for path in sorted(queue.glob("*.json"))[:limit]:
        try:
            request = parse(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, RecursionError):
            request = None
        try:
            path.unlink()
        except OSError:
            continue  # outro leitor já pegou
        if request:
            out.append(request)
    return out
