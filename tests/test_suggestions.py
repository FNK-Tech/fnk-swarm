"""Menu de `/` e `@` no campo de várias linhas da aba Terminal, ponta a ponta."""

from __future__ import annotations

import pytest

from fnk_swarm.core.slash import parse_local
from fnk_swarm.widgets import HelpScreen

from .conftest import WIDE, log_text, make_app, new_instance
from .test_claude_session import until


def screen_text(app) -> str:
    return "\n".join("".join(s.text for s in strip) for strip in app.screen._compositor.render_strips())


@pytest.fixture
def project(tmp_path, monkeypatch):
    folder = tmp_path / "proj"
    for name in ("src/app.py", "src/api.py", "docs/guia de uso.md"):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
    monkeypatch.chdir(folder)
    return folder


def labels(menu) -> list[str]:
    return [item.label for item in menu.items]


async def test_slash_opens_filters_and_completes_with_tab(project):
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        panel = app.active_panel()
        menu = panel.suggestions
        assert not menu.is_open
        await pilot.press("/")
        await pilot.pause()
        assert menu.is_open and labels(menu)[:2] == ["/new", "/delete"]
        assert menu.region.height == menu.rows >= 4 and menu.region.bottom <= panel.prompt_input.region.y
        assert "/delete" in screen_text(app) and "Create an instance" in screen_text(app)
        await pilot.press("down")
        assert menu.index == 1
        await pilot.press("up", "up")
        assert menu.index == len(menu.items) - 1  # dá a volta
        await pilot.press("d", "e")
        await pilot.pause()
        assert labels(menu) == ["/delete"] and menu.index == 0
        await pilot.press("tab")
        await pilot.pause()
        assert panel.prompt_input.text == "/delete " and not menu.is_open
        assert app.view == "terminal" and panel.prompt_input.has_focus  # Tab não trocou de aba
        await pilot.press("tab")  # menu fechado: volta a trocar de aba
        assert app.view == "diff"


async def test_files_filter_and_complete_with_enter_without_sending(project):
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        panel = app.active_panel()
        menu, field = panel.suggestions, panel.prompt_input
        await pilot.press(*"veja @")
        await until(lambda: menu.is_open)
        assert set(labels(menu)) == {"src/app.py", "src/api.py", "docs/guia de uso.md"}
        await pilot.press(*"ap")
        await pilot.pause()
        assert set(labels(menu)) == {"src/app.py", "src/api.py"}
        await pilot.press("down")
        chosen = labels(menu)[1]
        await pilot.press("enter")
        await pilot.pause()
        assert field.text == f"veja @{chosen} " and not panel.session.messages
        await pilot.press(*"e @guia", "tab")
        await pilot.pause()
        assert field.text == f'veja @{chosen} e @"docs/guia de uso.md" '
        # segunda linha do campo: o trecho certo é trocado
        await pilot.press("ctrl+j", *"@api", "enter")
        await pilot.pause()
        assert field.text.endswith("\n@src/api.py ")


async def test_escape_closes_only_the_menu(project):
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        panel = app.active_panel()
        await pilot.press("/")
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        assert not panel.suggestions.is_open and panel.prompt_input.has_focus
        await pilot.press("n")
        await pilot.pause()
        assert not panel.suggestions.is_open  # fica fechado até o gatilho recomeçar
        await pilot.press("backspace", "backspace", "/")
        await pilot.pause()
        assert panel.suggestions.is_open
        await pilot.press("x", "y", "z", "q")
        await pilot.pause()
        assert not panel.suggestions.is_open  # nada combina
        await pilot.press("escape")
        await pilot.pause()
        assert not panel.prompt_input.has_focus


async def test_click_accepts_the_row(project):
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        panel = app.active_panel()
        await pilot.press("/")
        await pilot.pause()
        await pilot.click(panel.suggestions, offset=(5, 1))
        await pilot.pause()
        assert panel.prompt_input.text == "/delete " and panel.prompt_input.has_focus


async def test_local_commands_run_in_the_app_not_in_the_agent(project):
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        first = app.active_panel()
        await pilot.press(*"/new", "enter")
        await pilot.pause()
        assert len(app.instances) == 2 and first.session.messages == []
        await pilot.press(*"/new auth api", "enter")
        await pilot.pause()
        assert app.active_session.title == "auth api" and app.active_panel().prompt_input.has_focus
        await pilot.press(*"/delete", "enter")  # sem número: só avisa
        await pilot.pause()
        assert len(app.instances) == 3
        await pilot.press(*"/delete 1 3", "enter")
        await until(lambda: [s.number for s in app.instances] == [2])
        app.activate(app.instances[0].id, focus_input=True)
        await pilot.pause()
        await pilot.press(*"/help", "enter")
        await pilot.pause()
        assert isinstance(app.screen, HelpScreen)


async def test_other_slash_text_still_goes_to_the_agent(project):
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        panel = app.active_panel()
        await pilot.press(*"/review src", "enter")
        await until(lambda: "fake: /review src" in log_text(panel))


def test_parse_local():
    assert parse_local("/new") == ("new", "")
    assert parse_local(" /new  auth api \n") == ("new", "auth api")
    assert parse_local("/delete 2 3") == ("delete", "2 3")
    for text in ("new", "/newer", "/new\nmais", "/help me", "/commit", "x /new", ""):
        assert parse_local(text) is None, text


@pytest.mark.parametrize("size", [(130, 38), (90, 30), (64, 24), (44, 16)])
@pytest.mark.parametrize("lang", ["en", "ja"])
async def test_menu_fits_every_size(project, size, lang):
    app = make_app(language=lang)
    async with app.run_test(size=size) as pilot:
        await app.add_session(focus_input=True)
        await pilot.pause()
        await pilot.press("/")
        await pilot.pause()
        menu = app.active_panel().suggestions
        assert menu.is_open and menu.region.height == menu.rows
        assert menu.region.right <= size[0] and app.active_panel().output.region.height > 0
        assert "/new" in screen_text(app)
