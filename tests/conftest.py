from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest

from fnk_swarm.app import FnkSwarmApp
from fnk_swarm.core.agents import AgentSpec
from fnk_swarm.core.config import AppConfig, Settings

# Agente falso multiplataforma: lê o prompt do stdin (como `claude -p`) e responde ao pedido
# do usuário (a regra do Orquestrador, se vier junto, é ignorada).
# "slow" -> demora (para testar Esc); "fail" -> sai com código 3;
# "blocks" -> responde como o Orquestrador guiado (nome + prompt em bloco ```text).
FAKE_SCRIPT = """\
import sys, time
prompt = sys.stdin.read().split("<user_request>")[-1].replace("</user_request>", "").strip()
print("fake: " + prompt[:60], flush=True)
if "slow" in prompt:
    time.sleep(10)
if "fail" in prompt:
    sys.exit(3)
if "blocks" in prompt:
    print("Instance: auth-api")
    print("```text")
    print("Implemente o login com JWT ✓")
    print("```")
    print("Instance: db-schema")
    print("```text")
    print("Crie o schema do banco")
    print("com duas tabelas: users e sessions")
    print("```", flush=True)
print("◆ done 完了", flush=True)
"""
FAKE = AgentSpec("fake", sys.executable, ("-c", FAKE_SCRIPT), description="fake agent")

# Agente falso que fica vivo e fala stream-json, com os eventos que o Claude Code 2.1 emite.
# As conversas ficam em FAKE_STORE/<uuid>; como no CLI real, `--resume` do que não existe e
# `--session-id` repetido são recusados antes de a vez começar. Palavras no pedido:
# "slow" demora; "die" morre no meio; "early" morre antes de a conversa existir; "error" devolve
# is_error; "refused" tem ferramentas recusadas por falta de permissão;
# "quota" bate no limite de uso (libera em FAKE_RESETS_AT); "big" responde 200 KB; "raw" mistura linhas que não são JSON; "recall" lista os pedidos
# da conversa; "tools" usa ferramentas e espera um arquivo
# FAKE_STORE/go-N antes de cada etapa seguinte; "bg" abre depois uma vez não solicitada; "fold" encaixa a próxima mensagem numa delas.
LIVE_SCRIPT = """\
import json, os, sys, time
from pathlib import Path
sys.stdin.reconfigure(encoding="utf-8")
mode, session = sys.argv[1], sys.argv[2]
store = Path(os.environ["FAKE_STORE"]) / session
if "--fork-session" in sys.argv:  # conversa nova que começa com a história da outra
    origin, session = store, sys.argv[sys.argv.index("--session-id") + 1]
    if not origin.exists():
        print("No conversation found", file=sys.stderr, flush=True)
        sys.exit(1)
    mode, store = "--session-id", store.parent / session
    history = origin.read_text(encoding="utf-8")

def emit(**event):
    print(json.dumps(event), flush=True)

def say(text, **extra):
    emit(type="assistant", parent_tool_use_id=None, message={"content": [{"type": "text", "text": text}]}, **extra)

def tool(ident, name, parent=None, **tool_input):
    block = {"type": "tool_use", "id": ident, "name": name, "input": tool_input}
    emit(type="assistant", parent_tool_use_id=parent, message={"content": [block]})

def done(ident, parent=None, content="SECRET-CONTENT", error=False, **result):
    block = {"type": "tool_result", "tool_use_id": ident, "content": content, "is_error": error}
    emit(type="user", parent_tool_use_id=parent, message={"content": [block]}, tool_use_result=result or None)

def gate(n):
    while not (store.parent / ("go-%d" % n)).exists():
        time.sleep(0.02)

def use_tools():
    say("before")
    tool("r", "Read", file_path=str(Path.cwd() / "src" / "[red]app[/red].py"))
    tool("b", "Bash", command="ls \\x1b[31m[bold]x[/bold]\\n  nope " + "y" * 300)
    gate(1)
    done("b", content="Exit code 2\\nls: boom", error=True)
    gate(2)
    done("r", file={"numLines": 42, "startLine": 1, "content": "SECRET-CONTENT"})
    tool("a", "Agent", description="explore 完了")
    tool("s", "Grep", parent="a", pattern="needle")
    gate(3)
    done("a", status="completed")
    tool(None, "Mystery", x=[1])
    emit(type="assistant", message={"content": [{"type": "tool_use", "name": 7, "input": "bad"}, 3, None]})
    emit(type="user", message="bad")
    say("after\\n```text\\nblock\\n```")

def refuse(text):
    print(text, file=sys.stderr, flush=True)
    sys.exit(1)

if mode == "--resume" and not store.exists():
    emit(type="result", is_error=True, subtype="error_during_execution", errors=["No conversation found"])
    refuse("No conversation found")
if mode == "--session-id" and store.exists():
    refuse("already in use")
if "--fork-session" in sys.argv:
    store.write_text(history, encoding="utf-8")
emit(type="system", subtype="hook_started")
folding = False
for line in sys.stdin:
    event = json.loads(line)
    uid, full = event["uuid"], event["message"]["content"][0]["text"]
    prompt = full.split("<user_request>")[-1].replace("</user_request>", "").strip()
    ids = {"user_message_uuid": uid, "user_message_uuids": [uid]}
    emit(type="command_lifecycle", state="queued", command_uuid=uid)
    if "early" in prompt:
        sys.exit(4)
    if folding:
        say("tail of the other turn")
    with store.open("a", encoding="utf-8") as f:
        f.write(json.dumps(full) + "\\n")
    emit(type="command_lifecycle", state="started", command_uuid=uid)
    if not folding:
        emit(type="system", subtype="init", user_message_uuids=[uid])
    emit(type="brand_new_event", data=[1, 2])
    say("pid=%d args=%s" % (os.getpid(), " ".join(sys.argv[1:])), **ids)
    say("live: " + prompt[:60])
    emit(type="assistant", parent_tool_use_id="t1", message={"content": [{"type": "text", "text": "SUBAGENT"}]})
    if "slow" in prompt:
        time.sleep(30)
    if "die" in prompt:
        sys.exit(5)
    if "raw" in prompt:
        print("plain stdout line", flush=True)
        print("plain stderr line ✓".encode("utf-8").decode("utf-8"), file=sys.stderr, flush=True)
    if "big" in prompt:
        say("x" * 200_000 + "END")
    if "recall" in prompt:
        say("recall: " + store.read_text(encoding="utf-8"))
    if "tools" in prompt:
        use_tools()
    if "blocks" in prompt:
        say("Instance: a\\n```text\\nfaça ✓\\n```")
    if "quota" in prompt:
        when = float(os.environ.get("FAKE_RESETS_AT", "0"))
        if when:
            emit(type="rate_limit_event", rate_limit_info={"status": "rejected", "resetsAt": when})
        emit(type="result", is_error=True, subtype="success", result="You've hit your 5-hour limit · resets 5pm", **ids)
        continue
    if "error" in prompt:
        emit(type="result", is_error=True, subtype="success", result="API Error: boom", **ids)
        continue
    emit(type="command_lifecycle", state="completed", command_uuid=uid)
    origin = {"origin": {"kind": "task-notification"}}
    count = len(store.read_text(encoding="utf-8").splitlines())
    spent = {"total_cost_usd": count / 4, "usage": {"input_tokens": 2, "output_tokens": 5,
             "cache_creation_input_tokens": 10, "cache_read_input_tokens": 100}}
    denied = [{"tool_name": name} for name in ("Bash", "Write", "Bash")] if "refused" in prompt else []
    emit(type="result", is_error=False, subtype="success", result="ok", permission_denials=denied, **spent, **ids,
         **(origin if folding else {}))
    folding = "fold" in prompt
    if "bg" in prompt or folding:
        emit(type="system", subtype="init")
        if "bgtool" in prompt:
            tool("x", "Bash", command="extra")
            gate(1)
            if "bgend" in prompt:
                sys.exit(6)
            done("x")
        say("unsolicited answer")
        if not folding:
            emit(type="result", is_error=False, subtype="success", result="unsolicited answer", **origin)
"""
LIVE = AgentSpec("live", sys.executable, ("-c", LIVE_SCRIPT),
                 first_run_args=("--session-id", "{session}"), next_run_args=("--resume", "{session}"),
                 autonomous_args=("--auto",), live_args=("--live",))
FORKS = replace(LIVE, name="forks", fork_args=("--resume", "{seed}", "--fork-session", "--session-id", "{session}"),
                model_args=("--model", "{model}"), models=("haiku", "opus"), no_mcp_args=("--strict-mcp-config",),
                light_args=("--strict-mcp-config", "--tools", "Bash,Read,Edit"),
                light_orchestrator_args=("--strict-mcp-config", "--tools", "Bash,Read"),
                review_args=("--permission-mode", "auto"), edit_args=("--permission-mode", "acceptEdits"))
MISSING = AgentSpec("ghost", "definitely-not-a-real-agent-xyz")
AGENTS = (FAKE, MISSING)

WIDE = (130, 40)


def make_config(**overrides) -> AppConfig:
    base = {"default_agent": "fake", "auto_start_orchestrator": False}
    return AppConfig.from_dict({**base, **overrides})


def make_app(tmp_path: Path | None = None, *, persist: bool = False, poll: bool = False,
             **overrides) -> FnkSwarmApp:
    settings = Settings(data_dir=tmp_path / "data", config_dir=tmp_path / "config") if tmp_path else Settings()
    return FnkSwarmApp(settings=settings, config=make_config(**overrides), persist=persist,
                       agents=AGENTS, poll_spawn=poll)


def log_text(panel) -> str:
    """Texto puro de tudo o que a saída de um AgentPanel mostrou, na ordem."""
    return panel.plain_text()


async def new_instance(pilot, name: str | None = None) -> None:
    """`n` + modal de nome: Enter aceita o nome sugerido; `name` substitui (texto já selecionado)."""
    await pilot.press("n")
    await pilot.pause()
    if name:
        await pilot.press(*name)
    await pilot.press("enter")
    await pilot.pause()


@pytest.fixture
def app_factory(tmp_path):
    def factory(**kwargs):
        return make_app(tmp_path, **kwargs)
    return factory
