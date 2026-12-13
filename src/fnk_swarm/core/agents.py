"""Agentes de terminal como subprocessos, sem tmux e sem nada exclusivo de POSIX.

- Binários localizados com `shutil.which()` (no Windows acha `.exe`, `.cmd`, `.bat` via PATHEXT).
- Processos com `asyncio.create_subprocess_exec` (lista de argumentos, nunca `shell=True`).
- Texto sempre em UTF-8 nos dois sentidos (`encoding` explícito; o filho recebe
  `PYTHONIOENCODING=utf-8` / `PYTHONUTF8=1`) para não cair em cp1252 no Windows.
- Chaves de API chegam ao filho só pelo ambiente herdado, nunca por argumento.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import shutil
import sys
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from pathlib import Path

ENCODING = "utf-8"
IS_WINDOWS = sys.platform == "win32"
# cmd.exe reinterpreta estes caracteres nos argumentos de .cmd/.bat (BatBadBut): recusamos.
_BATCH_UNSAFE = set('"%^&|<>!\r\n')


class AgentError(Exception):
    """Falha ao localizar ou iniciar um agente; a mensagem é segura para a UI."""


@dataclass(frozen=True)
class AgentSpec:
    name: str
    command: str  # nome do binário procurado no PATH
    args: tuple[str, ...] = ()
    description: str = ""


KNOWN_AGENTS: tuple[AgentSpec, ...] = (
    AgentSpec("claude", "claude", description="Claude Code"),
    AgentSpec("codex", "codex", description="OpenAI Codex CLI"),
    AgentSpec("opencode", "opencode", description="OpenCode"),
    AgentSpec("gemini", "gemini", description="Gemini CLI"),
    AgentSpec("aider", "aider", description="Aider"),
)


@dataclass(frozen=True)
class AgentAvailability:
    spec: AgentSpec
    path: Path | None

    @property
    def available(self) -> bool:
        return self.path is not None


def find_executable(command: str) -> Path | None:
    found = shutil.which(command)
    return Path(found) if found else None


def detect_agents(specs: Sequence[AgentSpec] = KNOWN_AGENTS) -> list[AgentAvailability]:
    return [AgentAvailability(spec, find_executable(spec.command)) for spec in specs]


def resolve_argv(command: str | Path, args: Sequence[str] = ()) -> list[str]:
    """Caminho absoluto do binário + argumentos. Levanta AgentError se não existir."""
    path = Path(command) if Path(command).is_absolute() else find_executable(str(command))
    if path is None or not path.exists():
        raise AgentError(f"agente {str(command)!r} não encontrado no PATH")
    if IS_WINDOWS and path.suffix.lower() in {".cmd", ".bat"}:
        bad = [a for a in args if _BATCH_UNSAFE & set(a)]
        if bad:
            raise AgentError(f"argumento inseguro para script {path.name}: {bad[0]!r}")
    return [str(path), *args]


def child_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = ENCODING
    env["PYTHONUTF8"] = "1"
    if extra:
        env.update(extra)
    return env


class AgentProcess:
    """Um agente rodando: stdout+stderr em linhas UTF-8, stdin para enviar tarefas."""

    def __init__(self, argv: Sequence[str], *, cwd: Path | None = None) -> None:
        if not argv:
            raise AgentError("comando vazio")
        self.argv = list(argv)
        self.cwd = cwd
        self._proc: asyncio.subprocess.Process | None = None

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.returncode is None

    @property
    def returncode(self) -> int | None:
        return self._proc.returncode if self._proc else None

    async def start(self) -> None:
        try:
            self._proc = await asyncio.create_subprocess_exec(
                *self.argv,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                cwd=self.cwd,
                env=child_env(),
            )
        except OSError as exc:
            raise AgentError(f"não foi possível iniciar {Path(self.argv[0]).name}: {exc.strerror}") from exc

    async def lines(self) -> AsyncIterator[str]:
        """Linhas da saída (sem \\r\\n), até o processo fechar o stdout."""
        assert self._proc is not None and self._proc.stdout is not None, "chame start() antes"
        while raw := await self._proc.stdout.readline():
            yield raw.decode(ENCODING, errors="replace").rstrip("\r\n")

    async def send(self, text: str) -> None:
        assert self._proc is not None and self._proc.stdin is not None, "chame start() antes"
        self._proc.stdin.write((text + "\n").encode(ENCODING))
        await self._proc.stdin.drain()

    async def wait(self) -> int:
        assert self._proc is not None, "chame start() antes"
        return await self._proc.wait()

    async def stop(self, timeout: float = 3.0) -> None:
        """terminate() (TerminateProcess no Windows, SIGTERM em POSIX); kill() se não sair."""
        if not self.running:
            return
        assert self._proc is not None
        with contextlib.suppress(ProcessLookupError):
            self._proc.terminate()
        try:
            await asyncio.wait_for(self._proc.wait(), timeout)
        except TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                self._proc.kill()
            await self._proc.wait()


async def run_agent(
    command: str | Path, args: Sequence[str] = (), *, cwd: Path | None = None
) -> AsyncIterator[str]:
    """Roda um comando até o fim, devolvendo cada linha de saída."""
    proc = AgentProcess(resolve_argv(command, args), cwd=cwd)
    await proc.start()
    try:
        async for line in proc.lines():
            yield line
        await proc.wait()
    finally:
        await proc.stop()
