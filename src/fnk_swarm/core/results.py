"""Resultado de cada vez dos agentes, publicado pelo app e lido por `fnk-swarm result`.

O app grava `user_data_dir/results/<app>/<número>.json` a cada mudança de estado de uma instância
(`.tmp` + `Path.replace`, como a fila de pedidos); o comando só lê. Assim o Orquestrador recebe a
resposta de uma instância sem abrir os transcripts do agente. A pasta some quando o app fecha.

O app grava enquanto o comando lê, e um `wait` errado faz o Orquestrador seguir sem o resultado:
- No Windows, a troca não é atômica para quem lê: por um instante o arquivo não abre, ou só o `.tmp` dele está
  na pasta. Sem nenhum dos dois é que a instância não existe (`_load`).
- No Windows, um arquivo aberto não pode ser trocado nem apagado: `_store` deixa a troca para uma thread.
- Ao fechar, `<app>.closed` aparece antes de o primeiro arquivo sumir: leia e só depois confira `is_open`.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

from fnk_swarm.core.limits import clock
from fnk_swarm.core.paths import ensure_data_dir, results_dir

USAGE_FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
MAX_CHANGES = 30  # arquivos listados por instância
SUMMARY_CHARS = 1500  # resumo padrão de `fnk-swarm result`
# App que caiu sem apagar a pasta: some quando outro app abre, depois deste tempo sem `keep_open`.
STALE_SECONDS = 24 * 60 * 60
CLOSED = ".closed"  # `<app>.closed`, ao lado da pasta do app
RETRY_SECONDS = 0.01
READ_SECONDS = 5.0  # uma troca não demora tanto: depois disso, o arquivo está preso ou o `.tmp` é resto

Outcome = Literal["ok", "error", "stopped", "limit"]
State = Literal["idle", "running", "ok", "error", "stopped", "limit"]


@dataclass(frozen=True)
class TurnResult:
    """Fim de uma vez do agente."""

    status: Outcome
    text: str
    usage: Mapping[str, int] = field(default_factory=dict)
    resets_at: float | None = None  # só com `limit`: quando o uso libera, se o agente informou
    denied: str = ""  # ferramentas recusadas por falta de permissão: "Bash ×2, Write"


def read_denied(event: Mapping[str, Any]) -> str:
    """O que o CLI recusou nesta vez porque precisaria da aprovação de alguém."""
    raw = event.get("permission_denials")
    names = [d.get("tool_name") for d in raw if isinstance(d, dict)] if isinstance(raw, list) else []
    counts = Counter(name for name in names if isinstance(name, str))
    return ", ".join(f"{name} ×{n}" if n > 1 else name for name, n in counts.items())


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
    denied: str = ""  # como em `TurnResult`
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


def _load(path: Path) -> Any:
    """JSON de `path`, esperando o fim da troca em curso. FileNotFoundError: ele não existe."""
    limit = time.monotonic() + READ_SECONDS
    while True:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, PermissionError) as exc:
            missing = isinstance(exc, FileNotFoundError) and not any(path.parent.glob(f"{path.name}*"))
            if missing or time.monotonic() >= limit:
                raise
        time.sleep(RETRY_SECONDS)


# Trocas recusadas porque alguém lia o arquivo, na ordem: destino -> `.tmp` já escrito (None = apagar o destino).
_refused: dict[Path, Path | None] = {}
_retrying = False  # há uma thread em `_retry`
_lock = threading.Lock()


def _swap(path: Path, tmp: Path | None) -> bool:
    """Põe `tmp` no lugar de `path` (None: só apaga `path`). False: o sistema recusou."""
    try:
        if tmp is None:
            path.unlink(missing_ok=True)
        else:
            tmp.replace(path)
    except FileNotFoundError:
        return True  # o app fechou e a pasta sumiu: não há mais o que trocar
    except OSError:
        return False
    return True


def _must_wait(path: Path) -> bool:
    """A resposta a um pedido só sai depois do estado publicado antes dela, ou o `wait` seguinte passa direto."""
    return path.name.startswith("reply-") and next(iter(_refused), path) != path


def _store(path: Path, tmp: Path | None) -> None:
    """Troca `path` agora ou, se for recusado, assim que der. Nunca espera: o app chama isto no laço da tela."""
    global _retrying
    with _lock:
        older = _refused.get(path)
        if not _must_wait(path) and _swap(path, tmp):
            _refused.pop(path, None)
        else:
            _refused[path] = tmp  # o mais novo fica no lugar do mais velho na fila
        if older is not None and not _swap(older, None):
            _refused[older] = None
        if _refused and not _retrying:
            threading.Thread(target=_retry, name="results-retry", daemon=True).start()
            _retrying = True


def _retry() -> None:
    """Refaz as trocas recusadas, numa thread, até acabarem."""
    global _retrying
    while True:
        time.sleep(RETRY_SECONDS)
        with _lock:
            for path, tmp in list(_refused.items()):
                if not _must_wait(path) and _swap(path, tmp):
                    del _refused[path]
            if not _refused:
                _retrying = False
                return


def write_json(path: Path, data: object) -> None:
    tmp = path.with_name(f"{path.name}.{os.urandom(4).hex()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    _store(path, tmp)


def _closed(folder: Path) -> Path:
    return folder.with_name(folder.name + CLOSED)


def _remove(folder: Path) -> None:
    """Apaga a pasta de um app. A marca de fechado vem antes de tudo e só sai depois da pasta.

    No Windows a pasta fica, com a marca, se alguém está lendo: o próximo app a apaga.
    """
    import shutil

    with suppress(OSError):
        _closed(folder).touch()
    shutil.rmtree(folder, ignore_errors=True)
    with suppress(OSError):
        if not folder.exists():
            _closed(folder).unlink()


def open_board(data_dir: Path, app_id: str) -> None:
    """Cria a pasta deste app e apaga as que sobraram: de apps fechados e, bem depois, dos que caíram."""
    ensure_data_dir(data_dir)
    root = ensure_data_dir(results_dir(data_dir))
    for old in root.iterdir():
        with suppress(OSError):
            if old.suffix == CLOSED:
                _remove(old.with_suffix(""))
                continue
            newest = max((p.stat().st_mtime for p in (old, *old.iterdir())), default=0.0)
            if time.time() - newest > STALE_SECONDS:
                _remove(old)
    ensure_data_dir(_folder(data_dir, app_id))


def keep_open(data_dir: Path, app_id: str) -> None:
    """Renova a data da pasta. Um app aberto pode passar dias sem gravar nada, e outro que abrisse a apagaria."""
    with suppress(OSError):
        os.utime(_folder(data_dir, app_id))


def close_board(data_dir: Path, app_id: str) -> None:
    _remove(_folder(data_dir, app_id))


def is_open(data_dir: Path, app_id: str) -> bool:
    folder = _folder(data_dir, app_id)
    return not _closed(folder).exists() and folder.is_dir()  # nesta ordem: a marca sai depois da pasta


def settings_file(data_dir: Path, app_id: str, name: str, settings: Mapping[str, object]) -> Path:
    """Opções de uma sessão para o `--settings` do agente: em arquivo, porque um `.cmd` do Windows
    recusa aspas em argumentos. Some com a pasta do app."""
    path = ensure_data_dir(_folder(data_dir, app_id)) / f"settings-{name}.json"
    write_json(path, settings)
    return path


def publish(data_dir: Path, app_id: str, record: Record) -> None:
    write_json(_folder(data_dir, app_id) / f"{record.number}.json", asdict(record))


def withdraw(data_dir: Path, app_id: str, number: int) -> None:
    _store(_folder(data_dir, app_id) / f"{number}.json", None)


def read(data_dir: Path, app_id: str, number: int) -> Record | None:
    """None: a instância não existe (ou o app fechou). OSError: existe, mas o arquivo não abre."""
    try:
        return Record.from_dict(_load(_folder(data_dir, app_id) / f"{number}.json"))
    except (FileNotFoundError, ValueError):
        return None


def read_all(data_dir: Path, app_id: str) -> list[Record]:
    """As instâncias, por número. O `.tmp` também conta: pode ser só ele na pasta (ver `_load`)."""
    names = {p.name.split(".")[0] for p in _folder(data_dir, app_id).glob("*.json*")}
    numbers = sorted(int(name) for name in names if name.isdecimal() and int(name))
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
         poll: float = 0.2, first: bool = False) -> tuple[dict[int, Record | None], bool]:
    """Espera as instâncias (todas, sem `numbers`) saírem de `running`.

    Com `first`, basta uma terminar; sem `numbers`, olha só as que estão trabalhando. Devolve o último
    estado de cada uma (None = não existe) e se a espera acabou. Levanta ValueError se o app fechar no meio.
    """
    limit = time.monotonic() + timeout
    targets = list(dict.fromkeys(numbers)) or [
        r.number for r in read_all(data_dir, app_id) if not first or r.state == "running"]
    while True:
        states = {n: read(data_dir, app_id, n) for n in targets}
        if not is_open(data_dir, app_id):  # depois de ler: no fechamento, os arquivos somem antes da pasta
            raise ValueError("FNK Swarm was closed.")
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
        rows += [Spent(**item) for item in _load(_folder(data_dir, app_id) / "others.json")]
    return [r for r in rows if r.cost or any(r.usage.values())]


def render_costs(rows: Sequence[Spent]) -> str:
    """Tabela alinhada pela largura visual (nomes podem ser CJK)."""
    from rich.cells import cell_len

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
    if record.denied:
        heading += (f"\nrefused for lack of permission: {record.denied}. "
                    "Only the user can allow it, in the app's Settings")
    if not record.text.strip():
        return heading
    text = record.text.strip()
    return f"{heading}\n{text if full else shorten(text, record.number)}"
