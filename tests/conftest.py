from __future__ import annotations

import sys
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
# is_error; "big" responde 200 KB; "raw" mistura linhas que não são JSON; "recall" lista os pedidos
# da conversa; "bg" abre depois uma vez não solicitada; "fold" encaixa a próxima mensagem numa delas.
LIVE_SCRIPT = """\
import json, os, sys, time
from pathlib import Path
sys.stdin.reconfigure(encoding="utf-8")
mode, session = sys.argv[1], sys.argv[2]
store = Path(os.environ["FAKE_STORE"]) / session

def emit(**event):
    print(json.dumps(event), flush=True)

def say(text, **extra):
    emit(type="assistant", parent_tool_use_id=None, message={"content": [{"type": "text", "text": text}]}, **extra)

def refuse(text):
    print(text, file=sys.stderr, flush=True)
    sys.exit(1)

if mode == "--resume" and not store.exists():
    emit(type="result", is_error=True, subtype="error_during_execution", errors=["No conversation found"])
    refuse("No conversation found")
if mode == "--session-id" and store.exists():
    refuse("already in use")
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
    if "blocks" in prompt:
        say("Instance: a\\n```text\\nfaça ✓\\n```")
    if "error" in prompt:
        emit(type="result", is_error=True, subtype="success", result="API Error: boom", **ids)
        continue
    emit(type="command_lifecycle", state="completed", command_uuid=uid)
    origin = {"origin": {"kind": "task-notification"}}
    emit(type="result", is_error=False, subtype="success", result="ok", **ids, **(origin if folding else {}))
    folding = "fold" in prompt
    if "bg" in prompt or folding:
        emit(type="system", subtype="init")
        say("unsolicited answer")
        if not folding:
            emit(type="result", is_error=False, subtype="success", result="unsolicited answer", **origin)
"""
LIVE = AgentSpec("live", sys.executable, ("-c", LIVE_SCRIPT),
                 first_run_args=("--session-id", "{session}"), next_run_args=("--resume", "{session}"),
                 autonomous_args=("--auto",), live_args=("--live",))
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
