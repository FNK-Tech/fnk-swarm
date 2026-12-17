from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from fnk_swarm.core import agents
from fnk_swarm.core.agents import (
    READ_COMMANDS,
    AgentError,
    AgentProcess,
    detect_agents,
    resolve_argv,
    run_agent,
)


def test_resolve_argv_uses_absolute_path_of_python():
    argv = resolve_argv(sys.executable, ["-c", "pass"])
    assert Path(argv[0]).is_absolute() and argv[1:] == ["-c", "pass"]


def test_resolve_argv_unknown_command():
    with pytest.raises(AgentError):
        resolve_argv("definitely-not-a-real-agent-xyz")


def test_detect_agents_marks_missing_binaries():
    spec = agents.AgentSpec("fake", "definitely-not-a-real-agent-xyz")
    [result] = detect_agents([spec])
    assert not result.available and result.path is None


async def test_run_agent_streams_utf8_lines():
    code = "print('olá ✓ ação'); print('◆ FNK')"
    lines = [line async for line in run_agent(sys.executable, ["-c", code])]
    assert lines == ["olá ✓ ação", "◆ FNK"]


async def test_agent_process_stdin_roundtrip_and_stop():
    code = "import sys\nfor line in sys.stdin:\n    print('eco:' + line.strip(), flush=True)"
    proc = AgentProcess(resolve_argv(sys.executable, ["-c", code]))
    await proc.start()
    assert proc.running
    await proc.send("tarefa ✓")
    line = await anext(proc.lines())
    assert line == "eco:tarefa ✓"
    await proc.stop()
    assert not proc.running and proc.returncode is not None


@pytest.mark.parametrize("drop", [False, True])
async def test_line_over_the_limit_does_not_raise(monkeypatch, drop):
    monkeypatch.setattr(agents, "LINE_LIMIT", 1000)
    code = "print('a'); print('x' * 50_000); print('b')"
    proc = AgentProcess(resolve_argv(sys.executable, ["-c", code]))
    await proc.start()
    lines = [line async for line in proc.lines(drop_long=drop)]
    await proc.wait()
    assert lines[0] == "a" and lines[-1] == "b"
    assert "".join(lines[1:-1]) == ("" if drop else "x" * 50_000)


async def test_start_failure_is_agent_error(tmp_path):
    proc = AgentProcess([str(tmp_path / "missing-binary")])
    with pytest.raises(AgentError):
        await proc.start()


def test_child_env_forces_utf8():
    env = agents.child_env()
    assert env["PYTHONIOENCODING"] == "utf-8" and env["PYTHONUTF8"] == "1"


@pytest.mark.skipif(sys.platform != "win32", reason="regra de .cmd/.bat só vale no Windows")
def test_batch_scripts_refuse_cmd_metacharacters(tmp_path):
    script = tmp_path / "agent.cmd"
    script.write_text("@echo off\r\necho ok\r\n", encoding="utf-8")
    with pytest.raises(AgentError):
        resolve_argv(script, ["a & del *"])
    assert resolve_argv(script, ["safe-arg"])[1] == "safe-arg"


def test_claude_spec_continues_session_and_unlocks_spawn(monkeypatch):
    monkeypatch.setattr(agents, "find_executable", lambda cmd: Path(sys.executable))
    claude = agents.spec_for("claude")
    first = claude.argv("ignored", session="abc-123", first_run=True)
    live = ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]
    assert first[1:] == ["-p", "--session-id", "abc-123", *live]  # prompt vai pelo stdin
    nxt = claude.argv("ignored", session="abc-123", first_run=False, autonomous=True)
    assert nxt[1:] == ["-p", "--resume", "abc-123", *live, "--allowedTools",
                       "Bash(fnk-swarm new:*)", "Bash(fnk-swarm delete:*)", "Bash(fnk-swarm spawn:*)",
                       "Bash(fnk-swarm send:*)", "Bash(fnk-swarm resume:*)", "Bash(fnk-swarm merge:*)",
                       *(f"Bash(fnk-swarm {c}:*)" for c in READ_COMMANDS)]
    guided = claude.argv("", session="abc-123", first_run=False, guided=True)
    assert guided[-len(READ_COMMANDS) - 1:] == ["--allowedTools", *(f"Bash(fnk-swarm {c}:*)" for c in READ_COMMANDS)]


def test_arg_mode_and_unknown_agents(monkeypatch):
    monkeypatch.setattr(agents, "find_executable", lambda cmd: Path(sys.executable))
    assert agents.spec_for("aider").argv("faça <x>")[1:] == ["--message", "faça <x>"]
    custom = agents.spec_for("my-cli")
    assert custom.command == "my-cli" and custom.prompt_via == "stdin"
    assert agents.spec_for("opencode").argv("p")[1:] == ["run"]


def test_missing_binary_raises_agent_not_found():
    with pytest.raises(agents.AgentNotFound):
        agents.spec_for("definitely-not-a-real-agent-xyz").argv("x")


async def test_prompt_via_stdin_roundtrip_utf8():
    code = "import sys; print('got:' + sys.stdin.read().strip())"
    proc = AgentProcess(resolve_argv(sys.executable, ["-c", code]))
    await proc.start()
    await proc.send("olá <nome> \"aspas\" % ^ & 中文")
    await proc.close_stdin()
    lines = [line async for line in proc.lines()]
    assert lines == ['got:olá <nome> "aspas" % ^ & 中文']
    assert await proc.wait() == 0


def test_child_env_exposes_fnk_swarm_and_extra():
    env = agents.child_env({"FNK_SWARM_DATA_DIR": "x"})
    assert env["FNK_SWARM_DATA_DIR"] == "x"
    assert str(Path(sys.executable).parent) in env["PATH"].split(os.pathsep)


def test_display_command_is_one_line_without_path():
    from fnk_swarm.widgets.agent_panel import display_command
    shown = display_command([str(Path("/usr/local/bin/claude")), "-p", "a\n  b"])
    assert shown == "claude -p a b"
    assert len(display_command(["x", "y" * 500])) == 120
