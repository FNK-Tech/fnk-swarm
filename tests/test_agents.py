from __future__ import annotations

import json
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
    shells = ("Bash", "PowerShell") if sys.platform == "win32" else ("Bash",)  # cada shell tem a sua regra
    every = ("new", "delete", "spawn", "send", "resume", "merge", *READ_COMMANDS)
    assert nxt[1:] == ["-p", "--resume", "abc-123", *live, "--allowedTools",
                       *(f"{shell}(fnk-swarm {c}:*)" for shell in shells for c in every)]
    guided = claude.argv("", session="abc-123", first_run=False, guided=True)
    assert guided[guided.index("--allowedTools") + 1:] == [
        f"{shell}(fnk-swarm {c}:*)" for shell in shells for c in READ_COMMANDS]


def test_instances_can_edit_with_every_cli_that_refuses_it_without_a_terminal():
    def args(name: str, choice: str) -> tuple[str, ...]:
        return agents.permission_args(agents.spec_for(name), choice, Path("nowhere"))

    assert args("codex", "auto") == args("codex", "edits") == ("--sandbox", "workspace-write")
    assert args("gemini", "auto") == args("gemini", "edits") == ("--approval-mode", "auto_edit")
    assert args("claude", "edits") == ("--permission-mode", "acceptEdits")
    for name in ("claude", "codex", "gemini", "opencode", "aider", "my-cli"):
        assert args(name, "agent") == ()
    for spec in agents.KNOWN_AGENTS:  # aprovar tudo exige confirmação do usuário na tela
        assert not {"--dangerously-skip-permissions", "bypassPermissions", "danger-full-access", "yolo", "--yolo",
                    "--auto", "--yes-always"} & {*spec.review_args, *spec.edit_args, *spec.args}


def test_automatic_permission_respects_the_mode_the_user_chose(tmp_path, monkeypatch):
    claude, home, project = agents.spec_for("claude"), tmp_path / "home", tmp_path / "project"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home))
    auto = ("--permission-mode", "auto")
    assert agents.permission_args(claude, "auto", project) == auto
    files = (home / "settings.json", project / ".claude" / "settings.json", project / ".claude" / "settings.local.json")
    for path in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        for text in ("{", "[]", "{}", json.dumps({"permissions": {"allow": []}}), json.dumps({"permissions": None})):
            path.write_text(text, encoding="utf-8")
            assert agents.permission_args(claude, "auto", project) == auto, (path, text)
        path.write_text(json.dumps({"permissions": {"defaultMode": "plan"}}), encoding="utf-8")
        assert agents.permission_args(claude, "auto", project) == ()
        assert agents.permission_args(claude, "edits", project) == ("--permission-mode", "acceptEdits")
        for mode in ("auto", "bypassPermissions"):  # o Claude Code não aceita estes dois de um projeto
            path.write_text(json.dumps({"permissions": {"defaultMode": mode}}), encoding="utf-8")
            assert agents.permission_args(claude, "auto", project) == (() if path == files[0] else auto)
        path.unlink()
    (project / ".git").mkdir()
    files[2].write_text(json.dumps({"permissions": {"defaultMode": "plan"}}), encoding="utf-8")
    inner = project / "sub" / "pasta"
    assert agents.permission_args(claude, "auto", inner) == ()  # aberto numa subpasta
    (inner / ".claude").mkdir(parents=True)
    files[2].replace(inner / ".claude" / "settings.local.json")
    assert agents.permission_args(claude, "auto", inner) == () and agents.permission_args(claude, "auto", project) == auto


def test_light_context_uses_the_shell_claude_code_will_find(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_GIT_BASH_PATH", raising=False)
    monkeypatch.setattr(agents, "IS_WINDOWS", False)
    assert agents._shell_tool() == "Bash"
    monkeypatch.setattr(agents, "IS_WINDOWS", True)
    git = tmp_path / "Git" / "cmd" / "git.exe"
    monkeypatch.setattr(agents.shutil, "which", lambda name: str(git))
    monkeypatch.setattr(agents, "DEFAULT_GIT", str(tmp_path / "outro" / "cmd" / "git.exe"))
    assert agents._shell_tool() == "PowerShell"  # git sem o Bash dele (scoop, MinGit)
    (tmp_path / "Git" / "bin").mkdir(parents=True)
    (tmp_path / "Git" / "bin" / "bash.exe").touch()
    assert agents._shell_tool() == "Bash"
    monkeypatch.setattr(agents.shutil, "which", lambda name: None)
    assert agents._shell_tool() == "PowerShell"
    monkeypatch.setenv("CLAUDE_CODE_GIT_BASH_PATH", "x")
    assert agents._shell_tool() == "Bash"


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
