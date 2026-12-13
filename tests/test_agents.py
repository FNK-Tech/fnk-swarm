from __future__ import annotations

import sys
from pathlib import Path

import pytest

from fnk_swarm.core import agents
from fnk_swarm.core.agents import AgentError, AgentProcess, detect_agents, resolve_argv, run_agent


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
