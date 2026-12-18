"""Texto colado: entra inteiro, aparece inteiro e chega igual ao agente."""

from __future__ import annotations

import asyncio
import hashlib
import json
import sys
import time

import pytest
from textual import events
from textual.geometry import Region

from fnk_swarm.app import FnkSwarmApp
from fnk_swarm.core.agents import AgentSpec
from fnk_swarm.core.config import Settings
from fnk_swarm.core.i18n import LANGUAGES
from fnk_swarm.core.models import SessionStatus
from fnk_swarm.widgets import NameScreen, PromptScreen
from fnk_swarm.widgets.prompt_area import PromptArea

from .conftest import LIVE, WIDE, log_text, make_app, make_config, new_instance

# Responde com o tamanho (em bytes) e o hash do que leu, sem o "\n" que o app põe no fim.
DIGEST = AgentSpec("digest", sys.executable, ("-c", """\
import hashlib, sys
data = sys.stdin.buffer.read().replace(b"\\r\\n", b"\\n")[:-1]
print(len(data), hashlib.sha256(data).hexdigest())
"""))
ARG = AgentSpec("arg", sys.executable, ("-c", "import sys; print(len(sys.argv[1]))"), prompt_via="arg")

TEXT = "    def f():\n\n\treturn '完了 👩‍💻'  \n\n- fim: ação\n"


def digest(text: str) -> str:
    data = text.encode("utf-8")
    return f"{len(data)} {hashlib.sha256(data).hexdigest()}"


def app_with(agent: AgentSpec) -> FnkSwarmApp:
    return FnkSwarmApp(settings=Settings(), config=make_config(default_agent=agent.name), agents=(agent,))


async def paste(pilot, text: str) -> None:
    """Como o driver entrega um bracketed paste: pelo app, para o campo com foco."""
    pilot.app.post_message(events.Paste(text))
    await pilot.pause()
    await pilot.pause()


async def finish(app, pilot) -> None:
    await app.workers.wait_for_complete()
    await pilot.pause()


@pytest.mark.parametrize("pasted", [TEXT, TEXT.replace("\n", "\r\n"), TEXT.replace("\n", "\r")],
                         ids=["lf", "crlf", "cr"])
async def test_paste_is_whole_and_reaches_the_agent_intact(pasted):
    app = app_with(DIGEST)
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        panel = app.active_panel()
        await paste(pilot, pasted)
        assert panel.prompt_input.text == TEXT
        assert panel.session.messages == []  # colar não envia
        screen = "\n".join("".join(s.text for s in strip) for strip in app.screen._compositor.render_strips())
        assert "    def f():" in screen and "- fim: ação" in screen
        await pilot.press("enter")
        await finish(app, pilot)
        assert panel.prompt_input.text == ""
        assert panel.session.messages[0].content == TEXT
        assert f"❯ {TEXT}" in log_text(panel)
        assert panel.last_reply() == digest(TEXT)


async def test_paste_in_the_new_agent_dialog():
    app = app_with(DIGEST)
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("N")
        await pilot.pause()
        await pilot.press("tab")
        await paste(pilot, TEXT)
        field = app.screen.query_one("#initial-prompt", PromptArea)
        assert isinstance(app.screen, PromptScreen) and field.text == TEXT
        assert field.size.height == TEXT.count("\n") + 1
        await pilot.press("tab")
        assert app.focused.id == "agent-select"
        await pilot.press("shift+tab", "enter")
        await pilot.pause()
        await finish(app, pilot)
        assert app.active_panel().last_reply() == digest(TEXT)


async def test_live_agent_receives_the_exact_text(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_STORE", str(tmp_path))
    app = app_with(LIVE)
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        panel = app.active_panel()
        await paste(pilot, TEXT)
        await pilot.press("enter")
        await finish(app, pilot)
        stored = (tmp_path / panel.session.agent_session).read_text(encoding="utf-8")
        assert json.loads(stored) == TEXT


async def test_paste_in_the_middle_over_selection_and_undo():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        field = app.active_panel().prompt_input
        await pilot.press(*"abcd", "left", "left")
        await paste(pilot, "1\r\n2")
        assert field.text == "ab1\n2cd" and field.cursor_index == len("ab1\n2")
        await pilot.press("ctrl+z")
        assert field.text == "abcd"
        await pilot.press("end", "shift+left", "shift+left")
        await paste(pilot, "X\n\nY")
        assert field.text == "abX\n\nY"
        app.copy_to_clipboard("\r\nZ")
        await pilot.press("ctrl+v")
        assert field.text == "abX\n\nY\nZ"


async def test_enter_sends_and_the_other_keys_break_the_line():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        panel = app.active_panel()
        await pilot.press("a", "shift+enter", "b", "ctrl+j", "c", "alt+enter", "d")
        assert panel.prompt_input.text == "a\nb\nc\nd" and not panel.session.messages
        await pilot.press("up", "x")  # a seta anda no texto, não troca de sessão
        assert panel.prompt_input.text == "a\nb\ncx\nd"
        await pilot.press("enter")
        await finish(app, pilot)
        assert panel.session.messages[0].content == "a\nb\ncx\nd"
        await pilot.press("ctrl+j", "space", "enter")  # só espaços: não envia e não apaga
        assert len(panel.session.messages) == 2 and panel.prompt_input.text == "\n "


def test_terminal_sequences_become_newline_keys():
    """O que o Textual entrega para cada tecla; Alt+Enter sem kitty só funciona pelo ajuste do módulo."""
    from textual._xterm_parser import XTermParser

    from fnk_swarm.widgets.prompt_area import NEWLINE_KEYS
    for sequence in ("\n", "\x1b\r", "\x1b[13;2u", "\x1b[13;3u", "\x1b[27;2;13~"):
        parser = XTermParser(False)
        keys = [event.key for event in parser.feed(sequence)]
        assert len(keys) == 1 and keys[0] in NEWLINE_KEYS, (sequence, keys)
    assert [event.key for event in XTermParser(False).feed("\r")] == ["enter"]


@pytest.mark.parametrize("size", [(130, 38), (44, 16)], ids=["130x38", "44x16"])
async def test_height_grows_up_to_a_cap_and_the_output_stays_visible(size):
    app = make_app()
    async with app.run_test(size=size) as pilot:
        await new_instance(pilot)
        panel = app.active_panel()
        field = panel.prompt_input
        assert field.size.height == 1
        await paste(pilot, "a\nb")
        assert field.size.height == 2
        field.set_text("palavra " * (size[0] // 8 + 2))  # uma linha só, quebrada pela largura
        await pilot.pause()
        assert field.size.height == 2
        panel.activity.start()
        await paste(pilot, "x\n" * 500)
        await pilot.pause()
        assert 3 <= field.size.height and field.region.height <= size[1] * 0.35
        assert field.max_scroll_y > 400
        assert panel.output.region.height >= 3 and panel.activity.region.height == 1
        assert panel.region.contains_region(field.region)
        field.set_text("")
        await pilot.pause()
        await pilot.pause()
        assert field.size.height == 1


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("size", [(130, 38), (90, 30), (64, 24), (80, 20), (44, 16)], ids=str)
async def test_dialog_with_long_text_fits(lang, size):
    app = make_app(language=lang)
    async with app.run_test(size=size) as pilot:
        await pilot.press("N")
        await pilot.pause()
        await pilot.press("tab")
        await paste(pilot, "x\n" * 500)
        await pilot.pause()
        dialog = app.screen.query_one(".dialog")
        assert dialog.max_scroll_y == 0
        assert app.focused.size.height >= 2
        for widget in dialog.query("Label, Input, PromptArea, Select"):
            assert widget.region.height >= 1 and dialog.region.contains_region(widget.region), widget


async def test_busy_session_keeps_the_text():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        panel = app.active_panel()
        await pilot.press(*"slow", "enter")
        await pilot.pause()
        await paste(pilot, TEXT)
        await pilot.press("enter")
        await pilot.pause()
        assert panel.prompt_input.text == TEXT and len(panel.session.messages) == 2
        panel.cancel_run()
        await pilot.pause(0.2)


async def test_text_too_big_for_the_command_line_comes_back():
    app = app_with(ARG)
    big = ("palavra " * 50 + "\n") * 3_000  # 1,2 MB: acima do limite dos três sistemas
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        panel = app.active_panel()
        panel.prompt_input.set_text(big)
        await pilot.press("enter")
        await finish(app, pilot)
        assert panel.session.status is SessionStatus.ERROR
        assert "✕ " in log_text(panel)
        assert panel.prompt_input.text == big


async def test_one_megabyte_arrives_whole_without_freezing():
    app = app_with(DIGEST)
    big = ("palavra " * 6 + "ç\n") * 20_400
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        panel = app.active_panel()
        started = time.perf_counter()
        await paste(pilot, big)
        assert panel.prompt_input.text == big
        assert time.perf_counter() - started < 10  # ~0,6 s; folga para a CI
        await pilot.press("enter")
        async with asyncio.timeout(30):
            await finish(app, pilot)
        assert panel.last_reply() == digest(big)


async def test_global_shortcuts_work_from_the_field():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot, "um")
        await pilot.press("escape")
        await new_instance(pilot, "dois")
        sessions = list(app.sessions)
        field = app.active_panel().prompt_input

        async def press(key):
            field.focus()
            await pilot.pause()
            await pilot.press(key)
            await pilot.pause()

        await paste(pilot, "a\nb")
        for back, forward in (("ctrl+pageup", "ctrl+pagedown"), ("alt+up", "alt+down")):
            await press(back)
            assert app.active_id == sessions[0]
            await pilot.press(forward)
            await pilot.pause()
            assert app.active_id == sessions[1]
        shown = app.sidebar.display
        await press("ctrl+b")
        assert app.sidebar.display != shown
        await press("ctrl+n")
        assert isinstance(app.screen, NameScreen)
        await pilot.press("escape")
        await pilot.pause()
        await press("tab")
        assert app.view == "diff"
        await pilot.press("tab", "tab")
        await pilot.pause()
        await press("escape")
        assert not field.has_focus and field.text == "a\nb"
        await press("ctrl+w")
        await pilot.press("enter")
        await pilot.pause()
        assert list(app.sessions) == sessions[:1]


async def test_late_repaint_of_a_closed_session_does_not_crash():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        field = app.active_panel().prompt_input
        await pilot.press("ctrl+w", "enter")
        await pilot.pause()
        assert not field.is_attached
        assert len(field.render_lines(Region(0, 0, 20, 3))) == 3


async def test_key_hook_sees_the_keys_first():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        panel = app.active_panel()
        field = panel.prompt_input
        await pilot.press(*"oi /co")
        seen = []
        field.key_hook = lambda key: seen.append(key) or True
        await pilot.press("up", "down", "enter", "escape")
        assert seen == ["up", "down", "enter", "escape"]
        assert field.has_focus and not panel.session.messages
        field.replace_span(3, field.cursor_index, "/commit ")
        assert field.text == "oi /commit " and field.cursor_index == len(field.text)


async def test_paste_in_normal_mode_goes_to_the_active_field():
    app = app_with(DIGEST)
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        panel = app.active_panel()
        await pilot.press("escape")
        await pilot.pause()
        assert app.focused is not panel.prompt_input
        await paste(pilot, TEXT)
        assert app.focused is panel.prompt_input
        assert panel.prompt_input.text == TEXT
        assert panel.session.messages == []
