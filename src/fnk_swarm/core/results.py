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
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from fnk_swarm.core.paths import ensure_data_dir, results_dir

USAGE_FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
SUMMARY_CHARS = 1500  # resumo padrão de `fnk-swarm result`
# App que caiu sem apagar a pasta: some quando outro app abre, depois deste tempo.
STALE_SECONDS = 24 * 60 * 60

Outcome = Literal["ok", "error", "stopped"]
State = Literal["idle", "running", "ok", "error", "stopped"]


@dataclass(frozen=True)
class TurnResult:
    """Fim de uma vez do agente."""

    status: Outcome
    text: str
    usage: Mapping[str, int] = field(default_factory=dict)


def read_usage(event: Mapping[str, Any]) -> dict[str, int]:
    """Os quatro contadores de um evento `result`; campo ausente ou inválido conta zero."""
    usage = event.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    return {k: usage[k] if type(usage.get(k)) is int else 0 for k in USAGE_FIELDS}


@dataclass(frozen=True)
class Record:
    """O que o app publica de uma instância."""

    number: int
    name: str
    agent: str
    state: State
    turn: int = 0  # quantas mensagens a instância já recebeu
    text: str = ""
    usage: Mapping[str, int] = field(default_factory=dict)  # da última vez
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
    numbers = sorted(int(p.stem) for p in _folder(data_dir, app_id).glob("*.json") if p.stem.isdecimal())
    return [r for n in numbers if (r := read(data_dir, app_id, n))]


def shorten(text: str, number: int, limit: int = SUMMARY_CHARS) -> str:
    """Começo e fim do texto: a conclusão do agente costuma vir no fim."""
    if len(text) <= limit:
        return text
    head, tail = limit * 2 // 3, limit // 3
    return (f"{text[:head].rstrip()}\n[... {len(text) - head - tail} characters omitted; "
            f"full text: fnk-swarm result {number} --full ...]\n{text[-tail:].lstrip()}")


_STATES = {"idle": "no task yet", "running": "still running", "ok": "done", "error": "failed",
           "stopped": "stopped by the user"}


def render(record: Record, *, full: bool = False) -> str:
    """Texto do comando, para o Orquestrador ler."""
    heading = f"## {record.number} · {record.name} ({record.agent}): {_STATES.get(record.state, record.state)}"
    if record.state in ("idle", "running") or not record.text.strip():
        return heading
    text = record.text.strip()
    return f"{heading}\n{text if full else shorten(text, record.number)}"
