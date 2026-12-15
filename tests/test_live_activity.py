"""Atividade em tempo real do Claude: passos, linha viva e a resposta sem eles."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from rich.cells import cell_len

from fnk_swarm.core import stream
from fnk_swarm.core.models import SessionStatus
from fnk_swarm.core.stream import Step, StepState
from fnk_swarm.widgets.agent_panel import CopyBar
from fnk_swarm.widgets.steps import StepLine, crop_left
from tests.conftest import WIDE
from tests.test_claude_session import ask, live_app, orchestrator, until  # noqa: F401

ROOT = Path.cwd()


# ---------- funções puras ----------

@pytest.mark.parametrize(("name", "tool_input", "expected"), [
    ("Read", {"file_path": str(ROOT / "src" / "a.py")}, str(Path("src", "a.py"))),
    ("Bash", {"command": "ls \x1b[31m-la\x1b[0m\n  | wc\x07"}, "ls -la | wc"),
    ("Grep", {"pattern": "a.*b"}, "a.*b"),
    ("WebFetch", {"url": "https://x.dev", "prompt": "p"}, "https://x.dev"),
    ("Agent", {"description": "explore", "prompt": "long"}, "explore"),
    ("TodoWrite", {"todos": [{"status": "completed"}, {"status": "in_progress", "activeForm": "Doing"}]}, "1/2 Doing"),
    ("TodoWrite", {"todos": 3}, ""),
    ("Unknown", {"secret": "x"}, ""),
    ("Read", None, ""),
    ("Bash", {"command": 5}, ""),
    (None, {}, ""),
    ([], {}, ""),
])
def test_target(name, tool_input, expected):
    assert stream.tool_target(name, tool_input, (ROOT,)) == expected


def test_path_outside_the_folder_stays_absolute():
    outside = str(ROOT.parent / "other" / "b.py")
    assert stream.tool_target("Edit", {"file_path": outside}, (ROOT,)) == outside


def test_names_and_text():
    assert stream.tool_name("mcp__github__create_issue") == "github › create_issue"
    assert stream.tool_name(None) == "?"
    assert len(stream.one_line("x" * 100_000)) == stream.MAX_TEXT
    assert stream.one_line("a\ud800\u202eb") == "ab"
    assert stream.elapsed(72) == "1:12" and stream.elapsed(3725) == "1:02:05"
    assert crop_left("a/完了/b.py", 8) == "…了/b.py"


def outcome(content="", error=False, result=None):
    block = {"type": "tool_result", "tool_use_id": "t", "content": content, "is_error": error}
    (found,) = stream.tool_outcomes({"type": "user", "message": {"content": [block]}, "tool_use_result": result})
    return found


def test_outcomes_summarize_without_content():
    assert outcome("body", result={"file": {"numLines": 3, "startLine": 5, "content": "body"}}).detail == "L5-7"
    assert outcome(result={"structuredPatch": [{"lines": ["+a", "+b", "-c", " d"]}]}).detail == "+2 -1"
    assert outcome(result={"filenames": [], "numFiles": 4}).detail == "×4"
    assert outcome("whole output", result={"stdout": "whole output"}).detail == ""
    assert outcome("Exit code 2\nls: no\nmore", error=True).detail == "Exit code 2: ls: no"
    assert outcome("<tool_use_error>File not found</tool_use_error>", error=True).detail == "File not found"
    assert outcome(result={"status": "async_launched"}).background


@pytest.mark.parametrize("message", [None, "x", {}, {"content": 1}, {"content": [None, 1, {"type": "tool_use"}]}])
def test_malformed_events_never_raise(message):
    stream.assistant_items({"type": "assistant", "message": message, "parent_tool_use_id": 3})
    assert stream.tool_outcomes({"type": "user", "message": message}) == []


# ---------- na tela ----------

def go(tmp_path, n):
    (tmp_path / "store" / f"go-{n}").touch()


def steps(panel):
    return {line.step.id or line.step.name: line.step for line in panel.query(StepLine)}


def screen(app) -> str:
    return "\n".join("".join(s.text for s in strip) for strip in app.screen._compositor.render_strips())


async def test_steps_show_live_in_order_and_stay_out_of_the_reply(live_app, tmp_path):  # noqa: F811
    app = live_app()
    async with app.run_test(size=(130, 38)) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        assert not panel.activity.display
        await panel.send("tools")
        await until(lambda: len(steps(panel)) == 2)
        await pilot.pause()
        # A vez está em curso (o agente espera go-1) e os dois passos paralelos já aparecem.
        assert panel.session.status is SessionStatus.RUNNING
        assert {s.state for s in steps(panel).values()} == {StepState.RUNNING}
        text = screen(app)
        assert "◆ Read " + str(Path("src", "[red]app[/red].py")) in text  # markup literal
        assert "◆ Bash ls [bold]x[/bold] nope" in text and "\x1b[31m" not in panel.plain_text()
        assert panel.activity.region.height == 1 and "Bash ls" in panel.activity.render().plain
        go(tmp_path, 1)
        await until(lambda: steps(panel)["b"].state is StepState.ERROR)
        assert steps(panel)["r"].state is StepState.RUNNING  # casados pelo id
        assert "Exit code 2: ls: boom" in panel.plain_text()
        assert "Read" in panel.activity.render().plain
        go(tmp_path, 2)
        await until(lambda: "s" in steps(panel))
        assert steps(panel)["r"].state is StepState.OK and "L1-42" in panel.plain_text()
        assert "  ↳ ◆ Grep needle  (explore 完了)" in panel.transcript
        go(tmp_path, 3)
        await until(lambda: not panel.session.is_busy)
        await pilot.pause()
        assert not panel.activity.display
        assert StepState.RUNNING not in {s.state for s in steps(panel).values()}
        assert {"Mystery", "7", "?"} & set(steps(panel)) >= {"Mystery", "?"}
        shown = panel.plain_text()
        order = [shown.index(x) for x in ("before", "Read", "Bash", "Agent", "Grep", "Mystery", "after")]
        assert order == sorted(order) and "SECRET-CONTENT" not in shown
        reply = panel.last_reply()
        assert reply.endswith("before\n\nafter\n```text\nblock\n```") and "Read" not in reply
        assert panel.blocks == ["block"] and panel.query_one(CopyBar).region.height == 1
        panel.copy_last_reply()
        assert app.clipboard == reply


@pytest.mark.parametrize("size", [(130, 38), (44, 16)])
async def test_lines_fit_the_screen(live_app, tmp_path, size):  # noqa: F811
    app = live_app(language="ja")
    async with app.run_test(size=size) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        await panel.send("tools")
        await until(lambda: len(steps(panel)) == 2)
        for current in (size, (44, 16), size):  # readapta ao redimensionar
            await pilot.resize_terminal(*current)
            await pilot.pause()
            for line in (*panel.query(StepLine), panel.activity):
                assert line.region.height == 1 and line.region.right <= current[0]
                assert 0 < cell_len(line.render().plain) <= line.content_size.width
            assert panel.query(StepLine).last().render().plain.endswith("…")
            assert "  0:" in panel.activity.render().plain
        assert "Bash" in screen(app)
        panel.cancel_run()
        await until(lambda: not panel.session.is_busy)


async def test_escape_settles_steps(live_app):  # noqa: F811
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        await panel.send("tools")
        await until(lambda: len(steps(panel)) == 2)
        await pilot.press("escape")
        await until(lambda: not panel.session.is_busy)
        await pilot.pause()
        assert {s.state for s in steps(panel).values()} == {StepState.STOPPED}
        assert "■ Read" in panel.plain_text() and not panel.activity.display


async def test_unsolicited_turn_shows_its_steps(live_app, tmp_path):  # noqa: F811
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        reply = await ask(panel, "bgtool")
        await until(lambda: "x" in steps(panel))
        await pilot.pause()
        assert panel.session.status is SessionStatus.READY and panel.activity.display
        assert panel.last_reply() == reply
        go(tmp_path, 1)
        await until(lambda: panel.last_reply() == "unsolicited answer")
        await until(lambda: not panel.activity.display)
        assert steps(panel)["x"].state is StepState.OK


async def test_death_outside_a_message_settles_steps(live_app, tmp_path):  # noqa: F811
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        await ask(panel, "bgtool bgend")
        await until(lambda: "x" in steps(panel))
        go(tmp_path, 1)
        await until(lambda: steps(panel)["x"].state is StepState.STOPPED)
        assert not panel.activity.display


async def test_background_subagent_outlives_the_turn(live_app):  # noqa: F811
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        panel._add_step(Step("a", "Agent", "bg"))
        panel._on_agent_event({"type": "user", "tool_use_result": {"status": "async_launched"}, "message": {
            "content": [{"type": "tool_result", "tool_use_id": "a"}]}}, None)
        panel._add_step(Step("c", "Read", "f", parent="a"))
        panel._on_agent_event({"type": "result"}, None)
        assert steps(panel)["c"].state is StepState.RUNNING
        panel._on_agent_event({"type": "system", "subtype": "task_notification", "tool_use_id": "a"}, None)
        assert steps(panel)["c"].state is StepState.STOPPED


async def test_hundreds_of_steps_stay_responsive(live_app):  # noqa: F811
    app = live_app()
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        panel = orchestrator(app)
        loop = asyncio.get_running_loop()
        worst = 0.0
        for i in range(400):
            start = loop.time()
            panel._add_step(Step(str(i), "Read", f"f{i}.py"))
            panel._finish_step(str(i), StepState.OK)
            await asyncio.sleep(0)
            worst = max(worst, loop.time() - start)
        await pilot.pause()
        start = loop.time()
        panel._add_step(Step("last", "Read", "z.py"))
        await pilot.pause()
        print(f"worst {worst:.3f}s, one more step {loop.time() - start:.3f}s")
        assert len(steps(panel)) == 401 and worst < 1 and loop.time() - start < 1
        assert "✓ Read f399.py" in screen(app) and "Read z.py" in screen(app)  # a saída acompanha o fim
