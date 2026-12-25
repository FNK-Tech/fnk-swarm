"""Mede o custo do FNK Swarm contra o Claude Code sozinho, na mesma tarefa.

Gasta tokens de verdade. Cada rodada usa um clone novo deste repositório (commit fixo), abre o
`FnkSwarmApp` sem tela, manda a tarefa ao Orquestrador e lê o `usage` de cada evento `result`.
Resultados e clones ficam fora do repositório (padrão: cache do usuário), e os transcripts que o
teste cria são apagados no fim.

    uv run python scripts/bench.py run --label antes --repeat 3
    uv run python scripts/bench.py report antes depois

Para medir outra versão, rode este arquivo com o Python do ambiente dela.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any
from uuid import uuid4

import platformdirs

COMMIT = "305a0f9"
SOLO = "Claude sozinho"
FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
FOLLOW_UP = "Qual foi o resultado de cada parte? Responda com uma linha por parte."
TASKS = {
    "small": (
        "São duas tarefas independentes, só de leitura (não altere nenhum arquivo): "
        "1) leia src/fnk_swarm/core/worktree.py e explique em até 5 linhas em que casos a pasta da "
        "instância é mantida ao fechar; "
        "2) leia src/fnk_swarm/core/spawn.py e explique em até 5 linhas como um pedido antigo expira."
    ),
    "medium": (
        "São três partes independentes, cada uma com código e teste. Rode só os testes dos arquivos que "
        "mexer, não faça commit e não atualize documentação. "
        "1) Crie src/fnk_swarm/core/textwidth.py com `truncate_cells(text: str, width: int) -> str`: corta "
        "pela largura visual (rich.cells.cell_len), terminando em '…' quando cortar, nunca passando de "
        "`width` (width <= 0 devolve ''); testes em tests/test_textwidth.py. "
        "2) Crie o subcomando `fnk-swarm agents`, que imprime uma linha por agente conhecido com o nome e "
        "`installed` ou `missing`, sem abrir o TUI; teste em tests/test_cli.py. "
        "3) Adicione `Storage.count_sessions() -> int` e `Storage.count_messages(session_id: str) -> int` "
        "em src/fnk_swarm/core/storage.py; testes em tests/test_storage.py."
    ),
}
# Cada parte da tarefa média vale em qualquer uma das pastas: no swarm, cada uma sai num worktree.
CHECKS = {
    "textwidth": (
        "from rich.cells import cell_len\n"
        "from fnk_swarm.core.textwidth import truncate_cells as f\n"
        "assert f('abc', 3) == 'abc' and f('abcd', 3) == 'ab…' and f('abc', 0) == '' and f('abc', -1) == ''\n"
        "assert all(cell_len(f('日本語テスト', n)) <= n for n in range(13)) and f('日本語', 6) == '日本語'\n"
        "assert f('日本語', 5) == '日本…' and f('abc', 1) == '…'\n"
        "from pathlib import Path; assert 'truncate_cells' in Path('tests/test_textwidth.py').read_text('utf-8')\n"
    ),
    "agents": (
        "import subprocess, sys\n"
        "r = subprocess.run([sys.executable, '-m', 'fnk_swarm', 'agents'], capture_output=True, text=True)\n"
        "lines = r.stdout.strip().splitlines()\n"
        "assert r.returncode == 0 and len(lines) == 5, r\n"
        "assert all(('installed' in x) != ('missing' in x) for x in lines) and 'claude' in lines[0]\n"
        "from pathlib import Path; assert '\"agents\"' in Path('tests/test_cli.py').read_text('utf-8')\n"
    ),
    "storage": (
        "import tempfile; from pathlib import Path\n"
        "from fnk_swarm.core.storage import Storage\n"
        "from fnk_swarm.core.models import Message, Role, Session\n"
        "with tempfile.TemporaryDirectory() as d, Storage(Path(d) / 'x.db') as s:\n"
        "    a = Session(title='a'); assert s.count_sessions() == 0; s.save_session(a)\n"
        "    s.add_message(a.id, Message(Role.USER, 'x'))\n"
        "    assert (s.count_sessions(), s.count_messages(a.id), s.count_messages('no')) == (1, 1, 0)\n"
        "assert 'count_sessions' in Path('tests/test_storage.py').read_text('utf-8')\n"
    ),
}


# ---------- números (puro, com teste) ----------


def turn_rows(events: list[tuple[str, int, dict[str, Any]]]) -> list[dict[str, Any]]:
    """(sessão, vez, evento) -> uma linha por `result`. O custo do evento é acumulado na conversa.

    Um evento `fork` (posto por `run_swarm`) diz de que sessão esta partiu: o CLI soma o custo dela.
    """
    rows: list[dict[str, Any]] = []
    spent: dict[str, float] = defaultdict(float)
    calls: dict[tuple[str, int], set[str]] = defaultdict(set)
    tools: dict[tuple[str, int], int] = defaultdict(int)
    first: dict[tuple[str, int], dict[str, int]] = {}
    for who, turn, event in events:
        if event.get("type") == "fork":
            spent[who] = spent[event["of"]]
        elif event.get("type") == "assistant":
            message = event.get("message") or {}
            usage = message.get("usage") or {}
            calls[who, turn].add(str(message.get("id")))
            first.setdefault((who, turn), {k: usage.get(k) or 0 for k in FIELDS})
            tools[who, turn] += sum(b.get("type") == "tool_use" for b in message.get("content") or ())
        elif event.get("type") == "result":
            usage = event.get("usage") or {}
            total = event.get("total_cost_usd") or 0.0
            cost = total - spent[who] if total >= spent[who] else total  # processo novo: recomeça
            spent[who] = total
            rows.append({
                "session": who, "turn": turn, **{k: usage.get(k) or 0 for k in FIELDS}, "cost": cost,
                "calls": len(calls.pop((who, turn), ())), "tools": tools.pop((who, turn), 0),
                "first_call": first.pop((who, turn), {}), "error": bool(event.get("is_error")),
            })
    return rows


def totals(rows: list[dict[str, Any]]) -> dict[str, float]:
    return {k: sum(r[k] for r in rows) for k in (*FIELDS, "cost", "calls", "tools")}


def _cells(values: dict[str, float]) -> str:
    numbers = " | ".join(f"{round(values[k]):,}".replace(",", ".") for k in FIELDS)
    return f"{numbers} | {values['calls']:.0f} | {values['tools']:.0f} | ${values['cost']:.3f}"


HEADER = ("| Sessão | input | output | cache criado | cache lido | chamadas | ferramentas | custo |\n"
          "|---|---|---|---|---|---|---|---|")


def run_table(run: dict[str, Any]) -> str:
    lines = [HEADER]
    lines += [f"| {r['session']}, msg {r['turn']} | {_cells(r)} |" for r in run["rows"]]
    return "\n".join([*lines, f"| **total** | {_cells(totals(run['rows']))} |"])


def summary(runs: list[dict[str, Any]]) -> str:
    """Média por (rótulo, tarefa, quem), com a faixa do custo e a nota da tarefa média."""
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for run in runs:
        groups[run["label"], run["task"], run["who"]].append(run)
    lines = ["| cenário | n | input | output | cache criado | cache lido | chamadas | ferramentas | custo | "
             "mín–máx | sessões | tempo | partes ok |", "|" + "---|" * 13]
    for (label, task, who), group in groups.items():
        each = [totals(r["rows"]) for r in group]
        mean = {k: statistics.fmean(t[k] for t in each) for k in each[0]}
        costs = [t["cost"] for t in each]
        sessions = statistics.fmean(len({r["session"] for r in run["rows"]}) for run in group)
        checks = [sum(r["checks"].values()) for r in group if r.get("checks")]
        ok = f"{sum(checks)}/{len(checks) * len(CHECKS)}" if checks else "-"
        seconds = statistics.fmean(r["seconds"] for r in group)
        lines.append(f"| {label} · {task} · {who} | {len(group)} | {_cells(mean)} | ${min(costs):.2f}–"
                     f"${max(costs):.2f} | {sessions:.1f} | {seconds:.0f} s | {ok} |")
    return "\n".join(lines)


# ---------- execução ----------


def clean_environment(work: Path) -> None:
    """Como num terminal comum: sem o que um Claude Code ou um app aberto passa aos filhos.

    O `fnk-swarm` que o Orquestrador chama tem de ser o da versão medida, não o instalado.
    """
    for name in list(os.environ):
        if name.startswith(("CLAUDE", "FNK_SWARM_", "VIRTUAL_ENV")) or name == "AI_AGENT":
            del os.environ[name]
    shim = work / "bin"
    shim.mkdir(parents=True, exist_ok=True)
    script = shutil.which("fnk-swarm", path=str(Path(sys.executable).parent))
    if script is None:
        raise SystemExit("bench: fnk-swarm não está no ambiente deste Python")
    shutil.copy2(script, shim)
    os.environ["PATH"] = os.pathsep.join((str(shim), os.environ.get("PATH", "")))


def stamped(event: dict[str, Any], started: float) -> dict[str, Any]:
    """O evento com o instante em que chegou, em segundos desde o começo da rodada."""
    return {**event, "_at": round(time.monotonic() - started, 1)}


async def run_solo(repo: Path, prompts: list[str], events: list, timeout: float, model: str) -> None:
    from fnk_swarm.core.agents import spec_for
    from fnk_swarm.core.live import LiveAgent

    turn, started = 1, time.monotonic()
    argv = spec_for("claude").argv("", session=str(uuid4()))
    agent = LiveAgent([*argv, *(("--model", model) if model else ())], cwd=repo,
                      on_event=lambda e, _t: events.append((SOLO, turn, stamped(e, started))), on_text=print)
    await agent.start()
    try:
        for turn, prompt in enumerate(prompts, 1):
            sent = await agent.send(prompt)
            await asyncio.wait_for(sent.wait(), timeout)
    finally:
        await agent.stop()


async def run_swarm(repo: Path, work: Path, prompts: list[str], events: list, timeout: float,
                    config: dict[str, Any]) -> dict[str, str]:
    """Devolve a última resposta de cada sessão."""
    from fnk_swarm.app import FnkSwarmApp
    from fnk_swarm.core.config import AppConfig, Settings
    from fnk_swarm.core.live import LiveAgent
    from fnk_swarm.core.paths import spawn_queue_dir

    original, started = LiveAgent.__init__, time.monotonic()
    names: dict[str, str] = {}

    def name_of(conversation: str) -> str:
        label = next((s.label for s in app.sessions.values() if s.agent_session == conversation), None)
        return names.setdefault(conversation, label or "contexto comum")

    def record(self: LiveAgent, argv: list[str], **kwargs: Any) -> None:
        argv = list(argv)
        flag = "--session-id" if "--session-id" in argv else "--resume"
        conversation = argv[argv.index(flag) + 1]
        if "--fork-session" in argv:
            events.append((name_of(conversation), 1, {"type": "fork",
                                                      "of": name_of(argv[argv.index("--resume") + 1])}))
        forward = kwargs.pop("on_event")

        def on_event(event: dict, turn: object) -> None:
            who = name_of(conversation)
            done = sum(w == who and e.get("type") == "result" for w, _, e in events)
            events.append((who, done + 1, stamped(event, started)))
            forward(event, turn)

        original(self, argv, on_event=on_event, **kwargs)

    LiveAgent.__init__ = record
    settings = AppConfig.from_dict({"language": "pt", "orchestrator_mode": "autonomous",
                                    "token_saver_agents": ["claude"], **config})
    data = work / "data"
    app = FnkSwarmApp(Settings(data_dir=data), settings, cwd=repo, poll_spawn=True)
    replies: dict[str, str] = {}
    try:
        async with app.run_test(size=(130, 38)) as pilot:
            await pilot.pause(1)
            panel = app.panel_for(app.orchestrator)

            async def settle() -> None:
                limit, quiet = time.monotonic() + timeout, 0
                while quiet < 5:
                    if time.monotonic() > limit:
                        raise TimeoutError
                    await pilot.pause(1)
                    queue = spawn_queue_dir(data)
                    waiting = queue.is_dir() and any(queue.glob("*.json"))
                    busy = waiting or any(s.is_busy for s in app.sessions.values())
                    quiet = 0 if busy else quiet + 1

            for prompt in prompts:
                await panel.send(prompt)
                await settle()
            for session in app.sessions.values():
                replies[session.label] = app.panel_for(session).last_reply()
    finally:
        LiveAgent.__init__ = original
    return replies


def check_parts(roots: list[Path]) -> dict[str, bool]:
    """Roda cada verificação em cada pasta; basta uma passar."""
    python = sys.executable
    results = {}
    for name, code in CHECKS.items():
        results[name] = any(
            subprocess.run([python, "-c", f"import sys; sys.path.insert(0, 'src')\n{code}"], cwd=root,
                           env={**os.environ, "PYTHONPATH": str(root / "src")}, capture_output=True,
                           timeout=60, check=False).returncode == 0
            for root in roots)
    return results


def erase_transcripts(sessions: set[str]) -> None:
    """Só os arquivos das conversas que esta rodada criou, pelo id."""
    projects = Path.home() / ".claude" / "projects"
    for session in sessions:
        for path in projects.glob(f"*/{session}*"):
            shutil.rmtree(path) if path.is_dir() else path.unlink()
            folder = path.parent
            if not any(p.is_file() for p in folder.rglob("*")):
                shutil.rmtree(folder)


def bench(home: Path, label: str, who: str, task: str, index: int, args: argparse.Namespace) -> dict:
    source = Path(__file__).resolve().parents[1]
    work = home / "work" / uuid4().hex[:8]
    work.mkdir(parents=True)
    repo = work / "fnk-swarm"
    subprocess.run(["git", "clone", "-q", str(source), str(repo)], check=True)
    subprocess.run(["git", "checkout", "-q", "-B", "main", args.commit], cwd=repo, check=True)
    clean_environment(work)
    events: list[tuple[str, int, dict]] = []
    prompts = [TASKS[task], FOLLOW_UP]
    replies: dict[str, str] = {}
    started, failure = time.monotonic(), ""
    try:
        if who == "solo":
            asyncio.run(run_solo(repo, prompts, events, args.timeout, args.model))
        else:
            replies = asyncio.run(run_swarm(repo, work, prompts, events, args.timeout, args.config))
    except TimeoutError:
        failure = "timeout"
    seconds = time.monotonic() - started
    listed = subprocess.run(["git", "worktree", "list", "--porcelain"], cwd=repo, capture_output=True,
                            text=True, encoding="utf-8", check=True).stdout
    roots = [Path(p) for p in re.findall(r"^worktree (.+)$", listed, re.M)]
    if who == "solo":
        replies[SOLO] = next((e.get("result") or "" for _, _, e in reversed(events)
                              if e.get("type") == "result"), "")
    commands = [(s, n, b["name"], json.dumps(b["input"], ensure_ascii=False)[:400], e["_at"])
                for s, n, e in events if e.get("type") == "assistant"
                for b in e["message"].get("content") or () if b.get("type") == "tool_use"]
    run = {
        "label": label, "task": task, "who": who, "index": index, "seconds": seconds, "failure": failure,
        "config": args.config, "model": args.model, "at": time.time(), "rows": turn_rows(events),
        "checks": check_parts(roots) if task == "medium" else {}, "replies": replies, "commands": commands,
        "timeline": [(e["_at"], s, n, e["type"]) for s, n, e in events if e.get("type") in ("assistant", "result")],
    }
    out = home / "runs" / label
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{task}-{who}-{index}.json"
    path.write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
    erase_transcripts({e["session_id"] for _, _, e in events if e.get("session_id")})
    shutil.rmtree(work, ignore_errors=True)
    return run


def load_runs(home: Path, labels: list[str]) -> list[dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8"))
            for label in labels for p in sorted((home / "runs" / label).glob("*.json"))]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--home", type=Path, default=Path(platformdirs.user_cache_dir("fnk-swarm-bench", False)))
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--label", required=True)
    run.add_argument("--repeat", type=int, default=3)
    run.add_argument("--task", choices=[*TASKS, "all"], default="all")
    run.add_argument("--who", choices=["swarm", "solo", "all"], default="all")
    run.add_argument("--config", type=json.loads, default={}, help="campos do config.json, em JSON")
    run.add_argument("--model", default="", help="modelo do Claude sozinho (padrão: o do CLI)")
    run.add_argument("--commit", default=COMMIT, help="commit do repositório em que os agentes trabalham")
    run.add_argument("--timeout", type=float, default=900)
    report = sub.add_parser("report")
    report.add_argument("labels", nargs="+")
    report.add_argument("--each", action="store_true", help="também a tabela de cada rodada")
    args = parser.parse_args()
    if args.command == "report":
        runs = load_runs(args.home, args.labels)
        if args.each:
            for r in runs:
                print(f"\n### {r['label']} · {r['task']} · {r['who']} #{r['index']} {r['failure']}\n{run_table(r)}")
        print(summary([r for r in runs if not r["failure"]]))
        return
    for index in range(1, args.repeat + 1):
        for task in TASKS if args.task == "all" else (args.task,):
            for who in ("solo", "swarm") if args.who == "all" else (args.who,):
                result = bench(args.home, args.label, who, task, index, args)
                print(f"\n### {args.label} · {task} · {who} #{index} {result['failure']} {result['checks']}\n"
                      f"{run_table(result)}", flush=True)
                if any(r["error"] for r in result["rows"]):
                    raise SystemExit("bench: o agente devolveu erro (limite de uso?); rodada inválida")


if __name__ == "__main__":
    main()
