"""Linha de comando do `fnk-swarm`.

O Orquestrador roda estes comandos o tempo todo, então nada aqui importa o Textual nem o `fnk_swarm.app`: só
`open_tui`, quando a tela vai mesmo abrir. O que um único comando usa é importado dentro dele.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from collections.abc import Callable, Sequence
from contextlib import suppress
from io import TextIOWrapper
from pathlib import Path
from typing import TYPE_CHECKING

from fnk_swarm import __version__
from fnk_swarm.core import background, results, spawn
from fnk_swarm.core.config import ConfigError, load_settings

if TYPE_CHECKING:
    from fnk_swarm.core.worktree import Worktree

WAIT_SECONDS = 570.0  # abaixo dos 10 minutos que o Bash do Claude Code aceita no máximo
RECENT_SECONDS = 60.0  # terminou há menos que isso: pode ter sido antes de o `wait` começar


def instance_number(text: str) -> int:
    if not re.fullmatch(r"[0-9]{1,6}", text) or int(text) == 0:
        raise argparse.ArgumentTypeError(f"{text!r} is not an instance number (1, 2, 3...)")
    return int(text)


def prompt_text(text: str) -> str:
    """`--prompt -`: o texto vem da entrada padrão, sem o shell trocar `$`, crases nem aspas dele."""
    if text != "-":
        return text
    return sys.stdin.buffer.read().decode("utf-8-sig", "replace")


def wait_seconds(text: str) -> float:
    try:
        seconds = float(text)
    except ValueError:
        seconds = -1.0
    if not 0 <= seconds <= 24 * 60 * 60:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number of seconds")
    return seconds


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fnk-swarm",
        description="FNK Swarm: orchestrate terminal AI agents (Claude Code, OpenCode, Codex...) "
        "in the current folder.",
    )
    parser.add_argument("-V", "--version", action="version", version=f"fnk-swarm {__version__}")
    sub = parser.add_subparsers(dest="command")
    sp = sub.add_parser("spawn", help="queue a new agent instance in the running FNK Swarm")
    sp.add_argument("--name", required=True, help="instance name shown in the sidebar")
    sp.add_argument("--prompt", required=True, type=prompt_text, help="task sent to the agent (-: read from stdin)")
    sp.add_argument("--agent", default=None, help="agent CLI (default: the one in Settings)")
    new = sub.add_parser("new", help="create an instance in the running FNK Swarm")
    new.add_argument("--name", default=None, help="instance name (default: 'instance N')")
    new.add_argument("--prompt", default=None, type=prompt_text,
                     help="task sent to the agent (-: read from stdin; default: none, stays idle)")
    new.add_argument("--agent", default=None, help="agent CLI (default: the one in Settings)")
    new.add_argument("--main", action="store_true",
                     help="work in the current folder instead of a new git worktree")
    new.add_argument("--model", default=None, help="model of the instance, such as haiku (default: the agent's own)")
    new.add_argument("--full", action="store_true",
                     help="load every tool, skill and MCP server of the agent instead of the light context")
    new.add_argument("--mcp", type=mcp_servers, default=None, metavar="SERVERS",
                     help="names of the only MCP servers to load, separated by commas (all: the same as --full)")
    send = sub.add_parser("send", help="send another task to an instance, which keeps its context")
    send.add_argument("number", type=instance_number, help="instance number shown in the sidebar")
    send.add_argument("--prompt", required=True, type=prompt_text,
                      help="task sent to the agent (-: read from stdin)")
    resume = sub.add_parser("resume", help="resume an instance paused by the usage limit, in the same conversation")
    resume.add_argument("number", type=instance_number, help="instance number shown in the sidebar")
    delete = sub.add_parser("delete", help="delete instances of the running FNK Swarm by number")
    delete.add_argument("numbers", nargs="+", type=instance_number, metavar="number",
                        help="instance number shown in the sidebar")
    result = sub.add_parser("result", help="print the last answer of an instance")
    result.add_argument("numbers", nargs="+", type=instance_number, metavar="number",
                        help="instance number shown in the sidebar")
    result.add_argument("--full", action="store_true", help="the whole text instead of a summary")
    wait = sub.add_parser("wait", help="wait for instances to finish and print their results")
    wait.add_argument("numbers", nargs="*", type=instance_number, metavar="number",
                      help="instance numbers (default: all)")
    wait.add_argument("--any", action="store_true", help="return as soon as one of them finishes")
    wait.add_argument("--timeout", type=wait_seconds, default=WAIT_SECONDS, metavar="S",
                      help=f"give up after this many seconds (default: {WAIT_SECONDS:.0f})")
    merge = sub.add_parser("merge", help="bring the changes of instances to the current checkout, without committing")
    merge.add_argument("numbers", nargs="+", type=instance_number, metavar="number",
                       help="instance number shown in the sidebar")
    sub.add_parser("cost", help="tokens and cost (at API prices) of each session of the running FNK Swarm")
    sub.add_parser("list", help="show every folder where FNK Swarm is running, with its instances")
    stop = sub.add_parser("stop", help="end FNK Swarm in the current folder, with all its agents")
    stop.add_argument("--all", action="store_true", help="end it in every folder, from anywhere")
    sub.add_parser("update", help="reinstall fnk-swarm from the git source it was installed from")
    return parser


def mcp_servers(text: str) -> list[str] | str:
    """`--mcp`: nomes, `[]` (none) ou "all"."""
    if text.strip() in ("all", "none"):
        return "all" if text.strip() == "all" else []
    names = [name.strip() for name in text.split(",") if name.strip()]
    if not names:
        raise argparse.ArgumentTypeError("expected all, none or server names")
    return names


def run_update() -> int:
    """`fnk-swarm update`: `uv tool install --force git+<origem da instalação>`."""
    import subprocess

    from fnk_swarm.core import update

    source = update.install_source()
    if source is None:
        print("fnk-swarm: not installed from git (editable or local install): use git pull instead.",
              file=sys.stderr)
        return 1
    argv = update.update_argv(source)
    manual = f"uv tool install --force {source.requirement}"
    if argv is None:
        print(f"fnk-swarm: uv not found in PATH. Install uv and run: {manual}", file=sys.stderr)
        return 1
    print(f"$ {manual}", flush=True)
    with update.executables_aside():
        code = subprocess.run(argv, check=False).returncode
    if code != 0:
        print(f"fnk-swarm: update failed (code {code}). Close FNK Swarm and run: {manual}",
              file=sys.stderr)
    elif background.SUPPORTED:
        print("fnk-swarm: sessions already running keep the old version. To switch, run "
              "`fnk-swarm stop --all` (it ends the agents of every folder) and open them again.")
    return code


def run_stop(everywhere: bool = False) -> int:
    """`fnk-swarm stop`: encerra o processo de fundo desta pasta (`--all`: de todas) e os agentes dele."""
    if os.environ.get(spawn.OWNER_ENV):
        print("fnk-swarm: stop can't be used by an agent.", file=sys.stderr)
        return 2
    settings = load_settings()
    if everywhere:
        return stop_everywhere(settings.data_dir)
    running = (background.SUPPORTED and settings.data_dir is not None
               and background.stop(background.endpoint(settings.data_dir, Path.cwd())))
    print("stopped" if running
          else "fnk-swarm: nothing is running in this folder (see where: fnk-swarm list; end all: fnk-swarm stop --all)")
    return 0


def run_list() -> int:
    """`fnk-swarm list`: as pastas com processo de fundo vivo e as sessões de cada uma."""
    data_dir = load_settings().data_dir
    found = False
    for where in background.known(data_dir) if background.SUPPORTED and data_dir is not None else []:
        owner = background.owner_of(data_dir, where.cwd)
        if owner is None:  # o processo morreu à força
            continue
        found = True
        print(where.cwd)
        for record in (results.read(data_dir, owner, 0), *results.read_all(data_dir, owner)):
            if record is not None:
                print(f"  {results.heading_of(record)}")
    if not found:
        print("fnk-swarm: nothing is running in any folder")
    return 0


def stop_everywhere(data_dir: Path | None) -> int:
    """Encerra uma pasta por vez, dizendo qual; a que falhar não impede as outras."""
    stopped = failed = 0
    for where in background.known(data_dir) if background.SUPPORTED and data_dir is not None else []:
        try:
            if background.stop(where):
                stopped += 1
                print(f"stopped: {where.cwd}", flush=True)
        except background.BackgroundError as exc:
            failed += 1
            print(f"fnk-swarm: {where.cwd}: {exc}", file=sys.stderr)
    if not stopped and not failed:
        print("fnk-swarm: nothing is running in any folder")
    return 1 if failed else 0


def run_attached(data_dir: Path, cwd: Path) -> int:
    """Conecta este terminal ao processo de fundo da pasta, subindo-o se preciso."""
    from fnk_swarm.attach import attach  # usa termios: não existe no Windows

    message = attach(background.connect_or_start(background.endpoint(data_dir, cwd)))
    if not message:
        print("fnk-swarm: connection lost. Run fnk-swarm again to reconnect.", file=sys.stderr)
        return 1
    print(message)
    return 0


def data_folder() -> Path:
    data_dir = load_settings().data_dir
    assert data_dir is not None  # `load_settings` sempre resolve
    return data_dir


def queue_owner(data_dir: Path) -> str | None:
    """Id do app que iniciou este agente ou, num terminal avulso, do que roda nesta pasta."""
    return os.environ.get(spawn.OWNER_ENV, "").strip() or background.owner_of(data_dir, Path.cwd())


def print_reply(data_dir: Path, path: Path, queued: str) -> int:
    """Desfecho do pedido, se o app que o atende está aberto; senão, só avisa que entrou na fila."""
    owner = queue_owner(data_dir)
    answer = (results.wait_reply(data_dir, owner, path.stem)
              if owner and results.is_open(data_dir, owner) else None)
    if answer is None:
        print(f"queued {queued} -> {path.name}")
        return 0
    ok, text = answer
    print(text if ok else f"fnk-swarm: {text}", file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 2


def warn_if_missing(agent: str | None) -> None:
    if not agent:
        return
    import shutil

    if shutil.which(agent.strip()) is None:
        print(f"fnk-swarm: warning: agent {agent!r} not found in PATH", file=sys.stderr)


def run_spawn(name: str, prompt: str, agent: str | None) -> int:
    data_dir = data_folder()
    warn_if_missing(agent)
    path = spawn.enqueue(data_dir, name, prompt, agent, owner=queue_owner(data_dir))
    return print_reply(data_dir, path, repr(name))


def run_new(name: str | None, prompt: str | None, agent: str | None, worktree: bool,
            model: str | None = None, mcp: Sequence[str] | None = None, full: bool = False) -> int:
    data_dir = data_folder()
    if mcp == "all":
        mcp, full = None, True
    path = spawn.enqueue_new(data_dir, name=name, prompt=prompt, agent=agent, worktree=worktree,
                             model=model, mcp=mcp, full=full, owner=queue_owner(data_dir))
    warn_if_missing(agent)
    return print_reply(data_dir, path, f"new {name or 'instance'!r}")


def run_send(number: int, prompt: str) -> int:
    data_dir, owner = open_app()
    path = spawn.enqueue_send(data_dir, number, prompt, owner=owner)
    return print_reply(data_dir, path, f"message for instance {number}")


def run_resume(number: int) -> int:
    data_dir, owner = open_app()
    return print_reply(data_dir, spawn.enqueue_resume(data_dir, number, owner=owner), f"resume {number}")


def run_delete(numbers: Sequence[int]) -> int:
    data_dir = data_folder()
    path = spawn.enqueue_delete(data_dir, numbers, owner=queue_owner(data_dir))
    print(f"queued delete {', '.join(map(str, numbers))} -> {path.name}")
    return 0


def open_app() -> tuple[Path, str]:
    """(pasta de dados, id do app) de quem responde aos comandos que leem as instâncias."""
    data_dir = data_folder()
    owner = queue_owner(data_dir)
    if not owner or not results.is_open(data_dir, owner):
        raise ValueError("no FNK Swarm is running in this folder.")
    return data_dir, owner


def tree_of(record: results.Record) -> Worktree | None:
    if not record.tree:
        return None
    from fnk_swarm.core.worktree import Worktree

    path, repo = Path(record.tree["path"]), Path(record.tree["repo"])
    return Worktree(path, path, record.tree["branch"], record.tree["base"], repo)


def render_result(record: results.Record, *, full: bool = False) -> str:
    changes = None
    if record.state not in ("idle", "running") and (tree := tree_of(record)):
        from fnk_swarm.core import worktree

        with suppress(worktree.WorktreeError, OSError):  # a resposta importa mais que a lista
            changes = worktree.changes(tree)
    return results.render(record, full=full, changes=changes)


def read_record(data_dir: Path, owner: str, number: int) -> results.Record:
    record = results.read(data_dir, owner, number)
    if record is None:
        open_app()  # ao fechar, os arquivos somem antes da pasta: diz que fechou, não que a instância não existe
        raise ValueError(f"there is no instance {number}.")
    return record


def for_each(numbers: Sequence[int], line: Callable[[int], str]) -> int:
    """Uma instância de cada vez: a que falhar não impede as outras."""
    code = 0
    for number in dict.fromkeys(numbers):
        try:
            print(line(number))
        except ValueError as exc:
            print(f"fnk-swarm: {exc}", file=sys.stderr)
            code = 2
    return code


def run_result(numbers: Sequence[int], full: bool) -> int:
    data_dir, owner = open_app()
    return for_each(numbers, lambda n: render_result(read_record(data_dir, owner, n), full=full))


def run_wait(numbers: Sequence[int], timeout: float, first: bool = False) -> int:
    data_dir, owner = open_app()
    # Sem números, a resposta de quem terminou faz tempo já foi lida: só uma linha, para poupar tokens.
    recent = time.time() - RECENT_SECONDS
    news = set(numbers) or {r.number for r in results.read_all(data_dir, owner)
                            if r.state == "running" or r.updated_at > recent}
    states, finished = results.wait(data_dir, owner, numbers, timeout=timeout, first=first)
    if not states:
        print("no instance is running." if first else "there are no instances.")
    for number, record in states.items():
        if record is None:
            print(f"## {number}: there is no such instance")
        elif news and number not in news:
            print(f"## {results.heading_of(record)}")
        else:
            print(render_result(record))
    if not finished:
        print(f"fnk-swarm: still running after {timeout:.0f} s. Run wait again to keep waiting.", file=sys.stderr)
        return 3
    return 0 if all(states.values()) else 2


def run_merge(numbers: Sequence[int]) -> int:
    data_dir, owner = open_app()
    return for_each(numbers, lambda n: merge_one(data_dir, owner, n))


def merge_one(data_dir: Path, owner: str, number: int) -> str:
    record = read_record(data_dir, owner, number)
    if record.state in ("running", "limit"):
        raise ValueError(f"instance {number} has not finished its task. Run: fnk-swarm wait {number}")
    tree = tree_of(record)
    if tree is None:
        raise ValueError(f"instance {number} works in the current folder: there is nothing to merge.")
    from fnk_swarm.core import worktree

    try:
        files = worktree.merge(tree)
    except worktree.WorktreeError as exc:
        if exc.reason != "conflict":
            raise ValueError(f"not merged: {exc}") from exc
        raise ValueError(f"not merged: the changes conflict with {tree.repo}. Nothing was changed there.\n"
                         f"{exc.detail[:results.SUMMARY_CHARS]}") from exc
    if not files:
        return f"instance {number} · {record.name} has no new changes to merge."
    return "\n".join([f"merged instance {number} · {record.name} into {tree.repo}, without committing:", *files])


def run_cost() -> int:
    rows = results.read_costs(*open_app())
    print(results.render_costs(rows) if rows else "nothing spent yet (only Claude Code reports its usage).")
    return 0


def run(args: argparse.Namespace) -> int:
    """Um subcomando; devolve o código de saída."""
    match args.command:
        case "update":
            return run_update()
        case "list":
            return run_list()
        case "stop":
            return run_stop(args.all)
        case "new":
            return run_new(args.name, args.prompt, args.agent, not args.main, args.model, args.mcp, args.full)
        case "delete":
            return run_delete(args.numbers)
        case "send":
            return run_send(args.number, args.prompt)
        case "resume":
            return run_resume(args.number)
        case "cost":
            return run_cost()
        case "result":
            return run_result(args.numbers, args.full)
        case "wait":
            return run_wait(args.numbers, args.timeout, args.any)
        case "merge":
            return run_merge(args.numbers)
        case "spawn":
            return run_spawn(args.name, args.prompt, args.agent)
        case _:
            return open_tui()


def open_tui() -> int:
    cwd = Path.cwd()  # agentes e Orquestrador rodam na pasta de onde o usuário chamou
    settings = load_settings(cwd)
    if (background.SUPPORTED and settings.data_dir is not None
            and sys.stdin.isatty() and sys.stdout.isatty()):
        return run_attached(settings.data_dir, cwd)
    from fnk_swarm.app import FnkSwarmApp

    app = FnkSwarmApp(settings=settings, persist=True, poll_spawn=True, cwd=cwd, check_updates=True)
    app.run()
    return app.return_code or 0


def main(argv: Sequence[str] | None = None) -> None:
    """Ponto de entrada do comando `fnk-swarm` (Linux, Windows e macOS)."""
    for stream in (sys.stdout, sys.stderr):  # num pipe do Windows seria cp1252, que não tem CJK nem emoji
        if isinstance(stream, TextIOWrapper) and not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    expected: tuple[type[Exception], ...] = (ConfigError, background.BackgroundError)
    if args.command:  # na tela, um destes seria um defeito: melhor o erro inteiro
        expected += (ValueError, OSError)
    try:
        code = run(args)
    except expected as exc:
        print(f"fnk-swarm: {exc}", file=sys.stderr)
        code = 2
    raise SystemExit(code)
