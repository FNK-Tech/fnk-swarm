"""Resultado de cada vez dos agentes, publicado pelo app e lido por `fnk-swarm result`.

O app grava `user_data_dir/results/<app>/<número>.json` a cada mudança de estado de uma instância
(`.tmp` + `Path.replace`, como a fila de pedidos); o comando só lê. Assim o Orquestrador recebe a
resposta de uma instância sem abrir os transcripts do agente. A pasta some quando o app fecha.
"""

from __future__ import annotations

import json
import re
import shutil
import time
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from rich.cells import cell_len

from fnk_swarm.core.limits import clock
from fnk_swarm.core.paths import ensure_data_dir, results_dir

USAGE_FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
MAX_CHANGES = 30  # arquivos listados por instância
SUMMARY_CHARS = 1500  # resumo padrão de `fnk-swarm result`
# App que caiu sem apagar a pasta: some quando outro app abre, depois deste tempo.
STALE_SECONDS = 24 * 60 * 60

Outcome = Literal["ok", "error", "stopped", "limit"]
State = Literal["idle", "running", "ok", "error", "stopped", "limit"]


@dataclass(frozen=True)
class TurnResult:
    """Fim de uma vez do agente."""

    status: Outcome
    text: str
    usage: Mapping[str, int] = field(default_factory=dict)
    resets_at: float | None = None  # só com `limit`: quando o uso libera, se o agente informou


def read_usage(event: Mapping[str, Any]) -> dict[str, int]:
    """Os quatro contadores de um evento `result`; campo ausente ou inválido conta zero."""
    usage = event.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    return {k: usage[k] if type(usage.get(k)) is int else 0 for k in USAGE_FIELDS}


@dataclass(frozen=True)
class Record:
    """O que o app publica de uma instância (número 0: o Orquestrador, só para o custo)."""

    number: int
    name: str
    agent: str
    state: State
    turn: int = 0  # quantas mensagens a instância já recebeu
    text: str = ""
    usage: Mapping[str, int] = field(default_factory=dict)  # da última vez
    resets_at: float | None = None
    total_usage: Mapping[str, int] = field(default_factory=dict)  # de todas as vezes
    cost: float = 0.0
    tree: Mapping[str, str] | None = None  # worktree: path, branch, base e repo; None = pasta atual
    updated_at: float = field(default_factory=time.time)

    @classmethod
    def from_dict(cls, raw: object) -> Record | None:
        """Campos desconhecidos são ignorados: quem lê pode ser de outra versão."""
        if not isinstance(raw, dict):
            return None
        try:
            return cls(**{k: v for k, v in raw.items() if k in cls.__dataclass_fields__})
        except TypeError:
            return None


def _folder(data_dir: Path, app_id: str) -> Path:
    if not re.fullmatch(r"[\w-]{1,64}", app_id):  # vem de uma variável de ambiente
        raise ValueError("invalid app id")
    return results_dir(data_dir) / app_id


def write_json(path: Path, data: object) -> None:
    tmp = path.with_name(f"{path.name}.{uuid4().hex[:8]}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    try:
        tmp.replace(path)
    except OSError:  # Windows: um leitor está com o arquivo aberto
        with suppress(OSError):
            time.sleep(0.05)
            tmp.replace(path)
        tmp.unlink(missing_ok=True)


def open_board(data_dir: Path, app_id: str) -> None:
    """Cria a pasta deste app e apaga as que sobraram de apps que caíram."""
    ensure_data_dir(data_dir)
    root = ensure_data_dir(results_dir(data_dir))
    for old in root.iterdir():
        with suppress(OSError):
            newest = max((p.stat().st_mtime for p in (old, *old.iterdir())), default=0.0)
            if time.time() - newest > STALE_SECONDS:
                shutil.rmtree(old, ignore_errors=True)
    ensure_data_dir(_folder(data_dir, app_id))


def close_board(data_dir: Path, app_id: str) -> None:
    shutil.rmtree(_folder(data_dir, app_id), ignore_errors=True)


def is_open(data_dir: Path, app_id: str) -> bool:
    return _folder(data_dir, app_id).is_dir()


def settings_file(data_dir: Path, app_id: str, name: str, settings: Mapping[str, object]) -> Path:
    """Opções de uma sessão para o `--settings` do agente: em arquivo, porque um `.cmd` do Windows
    recusa aspas em argumentos. Some com a pasta do app."""
    path = ensure_data_dir(_folder(data_dir, app_id)) / f"settings-{name}.json"
    write_json(path, settings)
    return path


def publish(data_dir: Path, app_id: str, record: Record) -> None:
    write_json(_folder(data_dir, app_id) / f"{record.number}.json", asdict(record))


def withdraw(data_dir: Path, app_id: str, number: int) -> None:
    with suppress(OSError):
        (_folder(data_dir, app_id) / f"{number}.json").unlink()


def read(data_dir: Path, app_id: str, number: int) -> Record | None:
    try:
        return Record.from_dict(json.loads(
            (_folder(data_dir, app_id) / f"{number}.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def read_all(data_dir: Path, app_id: str) -> list[Record]:
    """As instâncias, por número."""
    numbers = sorted(int(p.stem) for p in _folder(data_dir, app_id).glob("*.json")
                     if p.stem.isdecimal() and int(p.stem))
    return [r for n in numbers if (r := read(data_dir, app_id, n))]


def reply(data_dir: Path, app_id: str, request_id: str, text: str, *, ok: bool = True) -> None:
    """Resposta do app a um pedido da fila (ex.: o número da instância criada)."""
    write_json(_folder(data_dir, app_id) / f"reply-{request_id}.json", {"ok": ok, "text": text})


def wait_reply(data_dir: Path, app_id: str, request_id: str, timeout: float = 15.0) -> tuple[bool, str] | None:
    """Espera e consome a resposta; None se o app não respondeu a tempo."""
    path = _folder(data_dir, app_id) / f"reply-{request_id}.json"
    limit = time.monotonic() + timeout
    while time.monotonic() < limit and is_open(data_dir, app_id):
        with suppress(OSError, ValueError, KeyError, TypeError):
            raw = json.loads(path.read_text(encoding="utf-8"))
            answer = bool(raw["ok"]), str(raw["text"])
            path.unlink(missing_ok=True)
            return answer
        time.sleep(0.1)
    return None


def wait(data_dir: Path, app_id: str, numbers: Sequence[int] = (), *, timeout: float,
         poll: float = 0.5, first: bool = False) -> tuple[dict[int, Record | None], bool]:
    """Espera as instâncias (todas, sem `numbers`) saírem de `running`.

    Com `first`, basta uma terminar; sem `numbers`, olha só as que estão trabalhando. Devolve o último
    estado de cada uma (None = não existe) e se a espera acabou. Levanta ValueError se o app fechar no meio.
    """
    limit = time.monotonic() + timeout
    targets = list(dict.fromkeys(numbers)) or [
        r.number for r in read_all(data_dir, app_id) if not first or r.state == "running"]
    while True:
        if not is_open(data_dir, app_id):
            raise ValueError("FNK Swarm was closed.")
        states = {n: read(data_dir, app_id, n) for n in targets}
        running = [r is not None and r.state == "running" for r in states.values()]
        if not any(running) or (first and not all(running)):
            return states, True
        if time.monotonic() >= limit:
            return states, False
        time.sleep(min(poll, max(0.01, limit - time.monotonic())))


@dataclass(frozen=True)
class Spent:
    """Gasto sem instância aberta: contexto comum e instâncias já apagadas."""

    name: str
    usage: Mapping[str, int]
    cost: float


def publish_others(data_dir: Path, app_id: str, spent: Sequence[Spent]) -> None:
    write_json(_folder(data_dir, app_id) / "others.json", [asdict(s) for s in spent])


def read_costs(data_dir: Path, app_id: str) -> list[Spent]:
    """Orquestrador, instâncias abertas e o resto, nesta ordem; quem não gastou fica fora."""
    records = [read(data_dir, app_id, 0), *read_all(data_dir, app_id)]
    rows = [Spent(f"{r.number} · {r.name}" if r.number else r.name, r.total_usage, r.cost) for r in records if r]
    with suppress(OSError, ValueError, TypeError):
        raw = json.loads((_folder(data_dir, app_id) / "others.json").read_text(encoding="utf-8"))
        rows += [Spent(**item) for item in raw]
    return [r for r in rows if r.cost or any(r.usage.values())]


def render_costs(rows: Sequence[Spent]) -> str:
    """Tabela alinhada pela largura visual (nomes podem ser CJK)."""
    total = Spent("total", {k: sum(r.usage.get(k, 0) for r in rows) for k in USAGE_FIELDS},
                  sum(r.cost for r in rows))
    table = [["session", "input", "output", "cache write", "cache read", "cost"]]
    table += [[r.name, *(f"{r.usage.get(k, 0):,}" for k in USAGE_FIELDS), f"${r.cost:.2f}"] for r in (*rows, total)]
    widths = [max(cell_len(line[i]) for line in table) for i in range(len(table[0]))]
    lines = []
    for name, *numbers in table:
        cells = [name + " " * (widths[0] - cell_len(name)),
                 *(n.rjust(w) for n, w in zip(numbers, widths[1:], strict=True))]
        lines.append("  ".join(cells))
    return "\n".join(lines)


def shorten(text: str, number: int, limit: int = SUMMARY_CHARS) -> str:
    """Começo e fim do texto: a conclusão do agente costuma vir no fim."""
    if len(text) <= limit:
        return text
    head, tail = limit * 2 // 3, limit // 3
    return (f"{text[:head].rstrip()}\n[... {len(text) - head - tail} characters omitted; "
            f"full text: fnk-swarm result {number} --full ...]\n{text[-tail:].lstrip()}")


_STATES = {"idle": "no task yet", "running": "still running", "ok": "done", "error": "failed",
           "stopped": "stopped by the user"}


def heading_of(record: Record) -> str:
    """Uma linha: número, nome, agente e estado (o Orquestrador não tem número)."""
    state = _STATES.get(record.state, record.state)
    if record.state == "limit":
        when = f"it resumes by itself after {clock(record.resets_at)}" if record.resets_at else "reset time unknown"
        state = (f"paused by the usage limit; {when} (or fnk-swarm resume {record.number}). "
                 "Its conversation is kept: do not recreate it")
    number = f"{record.number} · " if record.number else ""
    return f"{number}{record.name} ({record.agent}): {state}"


def render(record: Record, *, full: bool = False, changes: Sequence[str] | None = None) -> str:
    """Texto do comando, para o Orquestrador ler. `changes`: o que a instância mudou no worktree dela."""
    heading = f"## {heading_of(record)}"
    if record.state in ("idle", "running"):
        return heading
    if record.tree:
        heading += f"\nfolder: {record.tree['path']} (branch {record.tree['branch']})"
    if changes is not None:
        more = f" (+{len(changes) - MAX_CHANGES} more)" if len(changes) > MAX_CHANGES else ""
        heading += f"\nchanges not merged yet: {', '.join(changes[:MAX_CHANGES]) or 'none'}{more}"
    if not record.text.strip():
        return heading
    text = record.text.strip()
    return f"{heading}\n{text if full else shorten(text, record.number)}"
