"""Fila local dos subcomandos `fnk-swarm new`, `send`, `resume`, `delete` e `spawn`.

O Orquestrador (no modo autônomo) roda `fnk-swarm new --name X --prompt Y`; o comando grava um
JSON em `user_data_dir("fnk-swarm")/spawn-queue/` e o TUI aberto consome a fila a cada segundo,
na ordem. `type` diz o pedido: `new`, `send`, `resume`, `delete` ou `spawn` (ausente = `spawn`, o formato antigo).
Arquivo + `Path.replace` atômico: funciona igual em Linux, Windows e macOS, sem sockets nem sinais.

A fila é uma só por usuário, mas pode haver vários apps abertos: `owner` é o id da execução do app
que criou o agente (variável `OWNER_ENV`). Cada app só consome os seus pedidos e os `new`/`spawn`
sem dono; os números do `delete`, do `send` e do `resume` só fazem sentido no app de quem pediu, então eles exigem dono.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass, field, replace
from itertools import count
from pathlib import Path

from fnk_swarm.core.paths import ensure_data_dir, spawn_queue_dir

OWNER_ENV = "FNK_SWARM_APP_ID"
MAX_PER_DRAIN = 16
# Um app aberto consome a fila a cada segundo: pedido de outro app parado há tanto tempo é resto.
STALE_SECONDS = 24 * 60 * 60
# No Windows o relógio tem resolução grossa (pedidos seguidos podem ter o mesmo time_ns):
# o número de sequência garante a ordem dentro de um processo.
_SEQUENCE = count()


NAME_MAX = 64
# Vira argumento do CLI: nunca pode começar com `-`.
_MODEL = re.compile(r"[A-Za-z0-9][\w.:/@#\[\]-]{0,127}")


@dataclass(frozen=True)
class SpawnRequest:
    """Criar uma instância (`new` e `spawn`)."""

    name: str | None = None  # None = `instance N`
    prompt: str | None = None  # None = criada parada
    agent: str | None = None  # None = agente padrão das configurações
    worktree: bool = True  # False = trabalha na pasta atual
    model: str | None = None  # None = o padrão do CLI
    mcp: tuple[str, ...] | None = None  # None = todos; () = nenhum
    full: bool = False  # todas as ferramentas, skills e servidores MCP, em vez do contexto leve
    id: str = field(default="", compare=False)  # identifica a resposta do app a quem pediu


@dataclass(frozen=True)
class DeleteRequest:
    """Apagar instâncias pelo número, resolvido só quando o TUI processa o pedido."""

    numbers: tuple[int, ...]


@dataclass(frozen=True)
class SendRequest:
    """Mensagem para uma instância que já existe; ocupada, recebe depois da vez em curso."""

    number: int
    prompt: str
    id: str = field(default="", compare=False)


@dataclass(frozen=True)
class ResumeRequest:
    """Retomar uma instância parada no limite de uso, sem esperar a hora."""

    number: int
    id: str = field(default="", compare=False)


Request = SpawnRequest | DeleteRequest | SendRequest | ResumeRequest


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
    if kind == "resume":
        if type(raw.get("number")) is not int or raw["number"] <= 0:
            raise ValueError("resume needs an instance number")
        return ResumeRequest(raw["number"])
    if kind == "send":
        number, prompt = raw.get("number"), _text(raw, "prompt")
        if type(number) is not int or number <= 0 or prompt is None:
            raise ValueError("send needs an instance number and a non-empty --prompt")
        return SendRequest(number, prompt)
    if kind not in ("new", "spawn"):
        raise ValueError(f"unknown request type: {kind!r}")
    name, prompt = _text(raw, "name"), _text(raw, "prompt")
    if kind == "spawn" and (name is None or prompt is None):
        raise ValueError("spawn needs non-empty --name and --prompt")
    worktree, full = raw.get("worktree", True), raw.get("full", False)
    if not isinstance(worktree, bool) or not isinstance(full, bool):
        raise ValueError("worktree and full must be true or false")
    if name is not None:
        name = " ".join(name.split())[:NAME_MAX].strip()  # uma linha só: vai na sidebar e na regra
    model, mcp = _text(raw, "model"), raw.get("mcp")
    if model is not None and not _MODEL.fullmatch(model):
        raise ValueError("--model must be a model name")
    if mcp is not None and not (isinstance(mcp, list) and all(isinstance(m, str) and m.strip() for m in mcp)):
        raise ValueError("--mcp must be all, none or server names separated by commas")
    return SpawnRequest(name, prompt, _text(raw, "agent"), worktree, model,
                        None if mcp is None else tuple(m.strip() for m in mcp), full)


def _write(data_dir: Path, data: dict[str, object], owner: str | None) -> Path:
    parse(data)
    queue = ensure_data_dir(spawn_queue_dir(data_dir))
    stem = f"{time.time_ns():020d}-{os.getpid():08d}-{next(_SEQUENCE):08d}-{os.urandom(4).hex()}"
    tmp = queue / f"{stem}.tmp"
    final = queue / f"{stem}.json"
    tmp.write_text(json.dumps({**data, "owner": owner or None, "created_at": time.time()},
                              ensure_ascii=False), encoding="utf-8")
    tmp.replace(final)
    return final


def enqueue(data_dir: Path, name: str, prompt: str, agent: str | None = None, *,
            owner: str | None = None) -> Path:
    """`fnk-swarm spawn`: nome e prompt obrigatórios."""
    return _write(data_dir, {"type": "spawn", "name": name, "prompt": prompt, "agent": agent or None},
                  owner)


def enqueue_new(data_dir: Path, *, name: str | None = None, prompt: str | None = None,
                agent: str | None = None, worktree: bool = True, model: str | None = None,
                mcp: Sequence[str] | None = None, full: bool = False, owner: str | None = None) -> Path:
    return _write(data_dir, {"type": "new", "name": name, "prompt": prompt, "agent": agent,
                             "worktree": worktree, "model": model,
                             "mcp": None if mcp is None else list(mcp), "full": full}, owner)


def enqueue_delete(data_dir: Path, numbers: Sequence[int], *, owner: str | None) -> Path:
    if not owner:
        raise ValueError("no FNK Swarm is running in this folder: instance numbers belong to one app. "
                         "Run delete in the folder where you opened it, or use the 'd' key in the app.")
    return _write(data_dir, {"type": "delete", "numbers": list(numbers)}, owner)


def enqueue_send(data_dir: Path, number: int, prompt: str, *, owner: str | None) -> Path:
    if not owner:
        raise ValueError("no FNK Swarm is running in this folder: instance numbers belong to one app.")
    return _write(data_dir, {"type": "send", "number": number, "prompt": prompt}, owner)


def enqueue_resume(data_dir: Path, number: int, *, owner: str | None) -> Path:
    if not owner:
        raise ValueError("no FNK Swarm is running in this folder: instance numbers belong to one app.")
    return _write(data_dir, {"type": "resume", "number": number}, owner)


def _is_stale(path: Path) -> bool:
    try:
        return time.time() - path.stat().st_mtime > STALE_SECONDS
    except OSError:
        return False


def drain(data_dir: Path, limit: int = MAX_PER_DRAIN, *, owner: str | None = None,
          unowned: bool = True) -> list[Request]:
    """Lê e remove até `limit` pedidos de `owner` ou sem dono, do mais antigo ao mais novo.

    Com `unowned=False`, os sem dono ficam na fila (o app está em segundo plano, sem terminal).

    Inválidos e `delete`/`send` sem dono são descartados. Os de outro app não são tocados nem contam no
    limite; só saem quando velhos demais para o app ainda estar aberto (`STALE_SECONDS`).
    """
    queue = spawn_queue_dir(data_dir)
    if not queue.is_dir():
        return []
    out: list[Request] = []
    taken = 0
    for path in sorted(queue.glob("*.json")):
        if taken >= limit:
            break
        raw: object = None
        request: Request | None = None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except OSError:
            continue  # outro leitor já pegou, ou está com o arquivo aberto (Windows)
        except (ValueError, RecursionError):
            pass
        sender = raw.get("owner") if isinstance(raw, dict) else None
        if sender is not None and sender != owner:
            if _is_stale(path):
                with suppress(OSError):
                    path.unlink()
            continue
        if isinstance(raw, dict) and sender is None and not unowned:
            continue
        try:
            request = parse(raw)
        except ValueError:
            pass
        if isinstance(request, (DeleteRequest, SendRequest, ResumeRequest)) and sender is None:
            request = None
        try:
            path.unlink()
        except OSError:
            continue  # outro leitor já pegou
        taken += 1
        if request and not isinstance(request, DeleteRequest):
            request = replace(request, id=path.stem)
        if request:
            out.append(request)
    return out
