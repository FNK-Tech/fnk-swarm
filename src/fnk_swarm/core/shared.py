"""Contexto inicial pago uma vez só e bifurcado por todas as sessões do Claude Code.

Cada conversa nova regrava ~34 mil tokens no cache (CLAUDE.md, skills, MCP): o pedido do usuário vem
antes deles na requisição e o caminho do worktree aparece no meio, então duas sessões nunca têm o mesmo
prefixo. Aqui uma conversa-semente, sem tarefa, é criada uma vez na pasta do app; as outras começam com
`--resume <semente> --fork-session` e leem esse prefixo do cache, a 1/40 do preço de gravar.

O worktree tem uma cópia do mesmo CLAUDE.md em outro caminho, que o CLI mandaria de novo:
`instruction_excludes` lista as cópias idênticas, para a opção `claudeMdExcludes`.
"""

from __future__ import annotations

import asyncio
import hashlib
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from fnk_swarm.core.live import Event, LiveAgent
from fnk_swarm.core.results import read_usage

SEED_PROMPT = "There is no task yet. Reply only: ok"
SEED_TIMEOUT = 90.0
# O cache dura 1 hora (ou 5 minutos, conforme o plano) desde o último uso; margem para a leitura.
LONG_TTL, SHORT_TTL = 55 * 60.0, 4 * 60.0
RETRY_AFTER = 10 * 60.0  # semente que falhou: as sessões seguem sem ela por um tempo
INSTRUCTIONS = ("CLAUDE.md", "AGENTS.md", ".claude/CLAUDE.md")
BRIEF_FILE, BRIEF_CHARS = ".fnk-swarm/brief.md", 1600


@dataclass
class Seed:
    id: str
    cost: float  # o CLI soma este valor ao `total_cost_usd` de quem bifurca
    usage: Mapping[str, int] = field(default_factory=dict)
    ttl: float = LONG_TTL
    used_at: float = field(default_factory=time.monotonic)

    @property
    def fresh(self) -> bool:
        return time.monotonic() - self.used_at < self.ttl


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except OSError:
        return None


def fingerprint(folder: Path) -> str:
    """Muda quando as instruções do projeto mudam: a semente antiga não serve mais."""
    digest = hashlib.sha256()
    for name in (*INSTRUCTIONS, "CLAUDE.local.md"):
        digest.update(repr((name, _read(folder / name))).encode())
    return digest.hexdigest()


def instruction_excludes(folder: Path, copy: Path) -> list[str]:
    """Arquivos de instrução de `copy` iguais aos de `folder`, que a semente já contém."""
    return [(copy / name).as_posix() for name in INSTRUCTIONS
            if (content := _read(copy / name)) is not None and content == _read(folder / name)]


def project_brief(folder: Path) -> str:
    """Resumo do projeto para quem roda sem as instruções dele: `.fnk-swarm/brief.md`, se existir, ou
    o começo do primeiro arquivo de apresentação. Vazio se não houver nenhum."""
    for name in (BRIEF_FILE, *INSTRUCTIONS, "README.md"):
        text = (_read(folder / name) or b"").decode("utf-8", "replace").strip()
        if text:
            if len(text) <= BRIEF_CHARS:
                return text
            cut = text[:BRIEF_CHARS]
            return cut[:cut.rfind("\n")].rstrip() if "\n" in cut else cut
    return ""


class SharedContext:
    """Cria, guarda e renova a semente. Todos os métodos rodam no loop do asyncio."""

    def __init__(self, on_created: Callable[[Seed], None] = lambda seed: None) -> None:
        self._on_created = on_created
        self._seeds: dict[tuple[str, ...], Seed] = {}
        self._failed: dict[tuple[str, ...], float] = {}
        self._tasks: dict[tuple[str, ...], asyncio.Task[Seed | None]] = {}

    async def get(self, argv: Callable[[str], Sequence[str]], cwd: Path,
                  env: Mapping[str, str] | None = None, profile: str = "") -> Seed | None:
        """Semente válida para `cwd`, criada se preciso; None = siga sem ela.

        O cache do provedor é separado por modelo e por lista de ferramentas: cada `profile` tem a sua.

        `argv(sessão)` é a linha de comando de uma conversa nova. Quem chega durante a criação espera
        a mesma; um chamador cancelado não a interrompe.
        """
        key = (str(cwd), await asyncio.to_thread(fingerprint, cwd), profile)
        seed = self._seeds.get(key)
        if seed is not None and seed.fresh:
            seed.used_at = time.monotonic()
            return seed
        if time.monotonic() - self._failed.get(key, -RETRY_AFTER) < RETRY_AFTER:
            return None
        task = self._tasks.get(key)
        if task is None:
            task = self._tasks[key] = asyncio.create_task(self._create(key, argv, cwd, env))
            task.add_done_callback(lambda _: self._tasks.pop(key, None))
        return await asyncio.shield(task)

    def forget(self, seed: Seed) -> None:
        """O agente recusou a semente (ex.: a conversa foi apagada)."""
        for key in [k for k, v in self._seeds.items() if v is seed]:
            del self._seeds[key]
            self._failed[key] = time.monotonic()

    async def close(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks)

    async def _create(self, key: tuple[str, ...], argv: Callable[[str], Sequence[str]], cwd: Path,
                      env: Mapping[str, str] | None) -> Seed | None:
        session = str(uuid4())
        short = False

        def watch(event: Event, _turn: object) -> None:
            nonlocal short
            message = event.get("message")
            usage = message.get("usage") if isinstance(message, dict) else None
            kinds = usage.get("cache_creation") if isinstance(usage, dict) else None
            short = short or bool(isinstance(kinds, dict) and kinds.get("ephemeral_5m_input_tokens"))

        result: Event | None = None
        with suppress(Exception):  # sem semente, a sessão começa do jeito comum e mostra o erro dela
            agent = LiveAgent(argv(session), cwd=cwd, env=dict(env or {}), on_event=watch,
                              on_text=lambda line: None)
            try:
                await agent.start()
                turn = await agent.send(SEED_PROMPT)
                await asyncio.wait_for(turn.wait(), SEED_TIMEOUT)
                result = turn.result
                await agent.finish()
            finally:
                await agent.stop()
        if result is None or result.get("is_error"):
            self._failed[key] = time.monotonic()
            return None
        cost = result.get("total_cost_usd")
        seed = Seed(session, float(cost) if isinstance(cost, (int, float)) else 0.0, read_usage(result),
                    SHORT_TTL if short else LONG_TTL)
        self._seeds = {k: v for k, v in self._seeds.items() if v.fresh} | {key: seed}
        self._on_created(seed)
        return seed
