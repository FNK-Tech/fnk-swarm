"""Agentes de terminal como subprocessos, sem tmux e sem nada exclusivo de POSIX.

- Binários localizados com `shutil.which()` (no Windows acha `.exe`, `.cmd`, `.bat` via PATHEXT).
- Processos com `asyncio.create_subprocess_exec` (lista de argumentos, nunca `shell=True`).
- Texto sempre em UTF-8 nos dois sentidos (`encoding` explícito; o filho recebe
  `PYTHONIOENCODING=utf-8` / `PYTHONUTF8=1`) para não cair em cp1252 no Windows.
- Chaves de API chegam ao filho só pelo ambiente herdado, nunca por argumento.
- Cada tarefa roda o CLI em modo não interativo (`opencode run`, `codex exec -`), um processo por
  tarefa. Com `AgentSpec.live_args` (Claude Code) o processo fica vivo entre as mensagens e fala
  stream-json: ver `core/live.py`.
  O prompt vai pelo **stdin** sempre que o CLI aceita: evita o limite de linha de comando do
  Windows e a reinterpretação de `< > " %` pelo cmd.exe em agentes instalados como `.cmd`.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import shutil
import sys
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

ENCODING = "utf-8"
IS_WINDOWS = sys.platform == "win32"
# cmd.exe reinterpreta estes caracteres nos argumentos de .cmd/.bat (BatBadBut): recusamos.
_BATCH_UNSAFE = set('"%^&|<>!\r\n')
# Maior linha de saída aceita. O padrão do asyncio (64 KB) não comporta eventos stream-json.
LINE_LIMIT = 32 * 1024 * 1024


class AgentError(Exception):
    """Falha ao localizar ou iniciar um agente; a mensagem é segura para a UI."""


class AgentNotFound(AgentError):
    """O binário do agente não está no PATH."""

    def __init__(self, command: str) -> None:
        super().__init__(f"agent {command!r} not found in PATH")
        self.command = command


@dataclass(frozen=True)
class AgentSpec:
    name: str
    command: str  # nome do binário no PATH (ou caminho absoluto)
    args: tuple[str, ...] = ()  # argumentos do modo não interativo
    prompt_via: Literal["stdin", "arg"] = "stdin"
    description: str = ""
    # Continuação da conversa por sessão ("{session}" vira o UUID da sessão).
    first_run_args: tuple[str, ...] = ()
    next_run_args: tuple[str, ...] = ()
    # Conversa nova que parte de uma semente (`core/shared.py`); vazio = o CLI não sabe bifurcar.
    fork_args: tuple[str, ...] = ()
    # Extras só para o Orquestrador: no modo autônomo (criar, apagar e ler instâncias)...
    autonomous_args: tuple[str, ...] = ()
    # ...e no guiado (só ler).
    guided_args: tuple[str, ...] = ()
    # Escolhas por instância: modelo ("{model}") e, no diálogo, os apelidos oferecidos.
    model_args: tuple[str, ...] = ()
    models: tuple[str, ...] = ()
    # Sem nenhum servidor MCP; vazio = o CLI não tem a opção (nem a lista em `--settings`).
    no_mcp_args: tuple[str, ...] = ()
    # Contexto leve: só as ferramentas essenciais, sem MCP nem skills. O Orquestrador só lê e roda comandos.
    light_args: tuple[str, ...] = ()
    light_orchestrator_args: tuple[str, ...] = ()
    # Sem terminal para perguntar, o CLI recusa o que pediria confirmação, até editar arquivos. Só para as
    # instâncias (`AppConfig.permissions`): o próprio CLI revisa cada ação, ou só edições na pasta dela.
    review_args: tuple[str, ...] = ()
    edit_args: tuple[str, ...] = ()
    # Um processo por sessão, vivo entre mensagens: argumentos que ligam o stream-json nos dois
    # sentidos. Vazio = um processo por tarefa.
    live_args: tuple[str, ...] = ()

    def argv(self, prompt: str, *, session: str = "", first_run: bool = True,
             autonomous: bool = False, guided: bool = False, seed: str = "",
             options: Sequence[str] = ()) -> list[str]:
        """Linha de comando de uma tarefa (o prompt entra aqui só se `prompt_via == "arg"`)."""
        session_args = self.next_run_args if not first_run else self.fork_args if seed else self.first_run_args
        session_args = tuple(a.replace("{session}", session).replace("{seed}", seed) for a in session_args)
        args = [*self.args, *session_args, *self.live_args, *options]
        if autonomous:
            args.extend(self.autonomous_args)
        elif guided:
            args.extend(self.guided_args)
        if self.prompt_via == "arg":
            args.append(prompt)
        return resolve_argv(self.command, args)


# Subcomandos que só leem o estado das instâncias.
READ_COMMANDS = ("result", "wait", "cost")


def _allow(*commands: str) -> tuple[str, ...]:
    # No Windows, uma regra do Bash não vale para a ferramenta PowerShell.
    shells = ("Bash", "PowerShell") if IS_WINDOWS else ("Bash",)
    return ("--allowedTools", *(f"{shell}(fnk-swarm {c}:*)" for shell in shells for c in commands))


DEFAULT_GIT = r"C:\Program Files\Git\cmd\git.exe"


def _shell_tool() -> str:
    """Ferramenta de shell do Claude Code no contexto leve. No Windows há o Bash (do Git for Windows, achado
    como o Claude Code o acha) e o PowerShell: as definições dos dois juntas custam 4 mil tokens a mais."""
    if not IS_WINDOWS or os.environ.get("CLAUDE_CODE_GIT_BASH_PATH"):
        return "Bash"
    found = any(git and (Path(git).parent.parent / "bin" / "bash.exe").is_file()
                for git in (shutil.which("git"), DEFAULT_GIT))
    return "Bash" if found else "PowerShell"


_SHELL = _shell_tool()


KNOWN_AGENTS: tuple[AgentSpec, ...] = (
    AgentSpec(
        "claude", "claude", ("-p",), description="Claude Code",
        first_run_args=("--session-id", "{session}"), next_run_args=("--resume", "{session}"),
        fork_args=("--resume", "{seed}", "--fork-session", "--session-id", "{session}"),
        autonomous_args=_allow("new", "delete", "spawn", "send", "resume", "merge", *READ_COMMANDS),
        guided_args=_allow(*READ_COMMANDS),
        live_args=("--input-format", "stream-json", "--output-format", "stream-json", "--verbose"),
        model_args=("--model", "{model}"), models=("haiku", "sonnet", "opus"),
        no_mcp_args=("--strict-mcp-config",),
        light_args=("--strict-mcp-config", "--tools", f"{_SHELL},Read,Edit,Write,Glob,Grep,WebFetch,WebSearch"),
        light_orchestrator_args=("--strict-mcp-config", "--tools", f"{_SHELL},Read"),
        review_args=("--permission-mode", "auto"), edit_args=("--permission-mode", "acceptEdits"),
    ),
    AgentSpec("opencode", "opencode", ("run",), description="OpenCode", model_args=("--model", "{model}")),
    AgentSpec("codex", "codex", ("exec", "-"), description="OpenAI Codex CLI",
              edit_args=("--sandbox", "workspace-write")),
    AgentSpec("gemini", "gemini", (), description="Gemini CLI", model_args=("--model", "{model}"),
              edit_args=("--approval-mode", "auto_edit")),
    AgentSpec("aider", "aider", ("--message",), prompt_via="arg", description="Aider"),
)


def spec_for(name: str, specs: Sequence[AgentSpec] = KNOWN_AGENTS) -> AgentSpec:
    """Spec conhecida pelo nome; um binário desconhecido recebe o prompt pelo stdin."""
    for spec in specs:
        if spec.name == name:
            return spec
    return AgentSpec(name, name)


def permission_args(spec: AgentSpec, choice: str, cwd: Path) -> tuple[str, ...]:
    """Argumentos de permissão de uma instância que roda em `cwd` (ver `AppConfig.permissions`)."""
    if choice == "edits":
        return spec.edit_args
    if choice != "auto" or (spec.name == "claude" and _claude_has_mode(cwd)):
        return ()
    return spec.review_args or spec.edit_args


def _claude_has_mode(cwd: Path) -> bool:
    """O usuário já escolheu um modo nas configurações do Claude Code? Então vale o dele."""
    user = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"
    root = next((folder for folder in (cwd, *cwd.parents) if (folder / ".git").exists()), cwd)
    local = [folder / ".claude" / "settings.local.json" for folder in (root, cwd)]  # no Windows é o da pasta atual
    for path in (user, cwd / ".claude" / "settings.json", *local):
        with contextlib.suppress(OSError, ValueError, AttributeError):  # ausente ou malformado
            mode = json.loads(path.read_text(encoding="utf-8")).get("permissions", {}).get("defaultMode")
            if mode and (path == user or mode not in ("auto", "bypassPermissions")):  # num projeto, ele ignora os dois
                return True
    return False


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


# Ordem de preferência na primeira execução (sem config.json).
FIRST_RUN_AGENTS = ("claude", "opencode", "codex", "gemini", "aider")


def first_available_agent(names: Sequence[str] = FIRST_RUN_AGENTS) -> str | None:
    return next((name for name in names if find_executable(name)), None)


def detect_agents(specs: Sequence[AgentSpec] = KNOWN_AGENTS) -> list[AgentAvailability]:
    return [AgentAvailability(spec, find_executable(spec.command)) for spec in specs]


def resolve_argv(command: str | Path, args: Sequence[str] = ()) -> list[str]:
    """Caminho absoluto do binário + argumentos. Levanta AgentError se não existir."""
    path = Path(command) if Path(command).is_absolute() else find_executable(str(command))
    if path is None or not path.exists():
        raise AgentNotFound(str(command))
    if IS_WINDOWS and path.suffix.lower() in {".cmd", ".bat"}:
        bad = [a for a in args if _BATCH_UNSAFE & set(a)]
        if bad:
            raise AgentError(f"argumento inseguro para script {path.name}: {bad[0]!r}")
    return [str(path), *args]


def child_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = ENCODING
    env["PYTHONUTF8"] = "1"
    # O `fnk-swarm` do venv atual fica alcançável pelo agente (para `fnk-swarm spawn`),
    # no fim do PATH para não sequestrar o `python` do projeto do usuário.
    scripts = str(Path(sys.executable).parent)
    path = env.get("PATH", "")
    if scripts not in path.split(os.pathsep):
        env["PATH"] = os.pathsep.join(p for p in (path, scripts) if p)
    if extra:
        env.update(extra)
    return env


class AgentProcess:
    """Um agente rodando: stdout+stderr em linhas UTF-8, stdin para enviar tarefas."""

    def __init__(
        self, argv: Sequence[str], *, cwd: Path | None = None, env: dict[str, str] | None = None,
        split_stderr: bool = False,
    ) -> None:
        if not argv:
            raise AgentError("comando vazio")
        self.argv = list(argv)
        self.cwd = cwd
        self.env = env
        self.split_stderr = split_stderr  # stderr lido à parte, com lines(stderr=True)
        self._proc: asyncio.subprocess.Process | None = None

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.returncode is None

    @property
    def returncode(self) -> int | None:
        return self._proc.returncode if self._proc else None

    @property
    def pid(self) -> int | None:
        return self._proc.pid if self._proc else None

    async def start(self) -> None:
        try:
            self._proc = await asyncio.create_subprocess_exec(
                *self.argv,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE if self.split_stderr else asyncio.subprocess.STDOUT,
                limit=LINE_LIMIT,
                cwd=self.cwd,
                env=child_env(self.env),
            )
        except OSError as exc:
            raise AgentError(f"não foi possível iniciar {Path(self.argv[0]).name}: {exc.strerror}") from exc

    async def lines(self, *, stderr: bool = False, drop_long: bool = False) -> AsyncIterator[str]:
        """Linhas da saída (sem \\r\\n), até o processo fechar o stream.

        Linha maior que LINE_LIMIT sai em pedaços; com `drop_long`, é descartada inteira.
        """
        assert self._proc is not None, "chame start() antes"
        stream = self._proc.stderr if stderr else self._proc.stdout
        assert stream is not None
        too_long = False
        while True:
            try:
                raw = await stream.readuntil(b"\n")
            except asyncio.IncompleteReadError as exc:  # EOF, com ou sem uma última linha sem \n
                raw = exc.partial
                if not raw:
                    return
            except asyncio.LimitOverrunError as exc:
                raw = await stream.readexactly(exc.consumed)
                too_long = True
                if not drop_long:
                    yield raw.decode(ENCODING, errors="replace")
                continue
            rest_of_long, too_long = too_long, False
            if rest_of_long and (drop_long or raw == b"\n"):
                continue
            yield raw.decode(ENCODING, errors="replace").rstrip("\r\n")

    async def send(self, text: str) -> None:
        assert self._proc is not None and self._proc.stdin is not None, "chame start() antes"
        try:
            self._proc.stdin.write((text + "\n").encode(ENCODING))
            await self._proc.stdin.drain()
        except OSError:  # o processo saiu antes de ler (BrokenPipe/ConnectionReset)
            pass

    def close_stdin_nowait(self) -> None:
        if self._proc is not None and self._proc.stdin is not None:
            self._proc.stdin.close()

    async def close_stdin(self) -> None:
        """Fecha o stdin (EOF): CLIs não interativos só começam depois disso."""
        assert self._proc is not None and self._proc.stdin is not None, "chame start() antes"
        self._proc.stdin.close()
        with contextlib.suppress(OSError):
            await self._proc.stdin.wait_closed()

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
