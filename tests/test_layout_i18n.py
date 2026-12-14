"""Nada pode estourar a borda em nenhum idioma/breakpoint (CJK = 2 colunas; de/ru/pt = palavras longas)."""

from __future__ import annotations

import pytest
from rich.cells import cell_len

from fnk_swarm.core.i18n import LANGUAGES
from fnk_swarm.widgets import Banner, FolderTabs

from .conftest import make_app

SIZES = {(130, 38): "wide", (90, 30): "medium", (64, 24): "compact", (44, 16): "compact"}
# Textos de uma linha só: precisam de nowrap + ellipsis e não podem crescer em altura.
ONE_LINE = (
    ".section-badge, .empty-hint, SessionItem .session-title, SessionItem .status, "
    "#session-info, .footer-variant, SettingsView .field-label, .switch-label, .copy-chip, .copy-label"
)


def assert_inside_screen(app, label: str) -> None:
    width = app.screen.size.width
    for widget in app.screen.query("*"):
        if not widget.display or widget.region.width == 0:
            continue
        region = widget.region
        assert region.x >= 0 and region.right <= width, f"{label}: {widget!r} {region} > {width}"


def assert_render_fits(widget, label: str) -> None:
    if widget.size.width == 0:
        return
    for line in widget.render().plain.splitlines():
        assert cell_len(line.rstrip()) <= widget.size.width, f"{label}: {line!r}"


def assert_single_lines(app, label: str) -> None:
    for widget in app.screen.query(ONE_LINE):
        if not widget.display or widget.region.width == 0:
            continue
        assert widget.styles.text_wrap == "nowrap", f"{label}: {widget!r}"
        assert widget.styles.text_overflow == "ellipsis", f"{label}: {widget!r}"
        assert widget.region.height <= (3 if widget.has_class("switch-label") else 1), f"{label}: {widget!r}"


def check_everything(app, label: str) -> None:
    assert_inside_screen(app, label)
    assert_render_fits(app.query_one(Banner), label)
    assert_render_fits(app.query_one(FolderTabs), label)
    assert_single_lines(app, label)


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("size", list(SIZES), ids=[f"{w}x{h}" for w, h in SIZES])
async def test_no_overflow_in_any_language(lang, size):
    app = make_app(language=lang, auto_start_orchestrator=True)
    async with app.run_test(size=size) as pilot:
        await pilot.pause()
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert app.screen.has_class(f"-{SIZES[size]}")
        check_everything(app, f"{lang} {size} orchestrator")

        panel = app.active_panel()
        assert panel is not None and panel.output.region.height >= 1, "painel do agente invisível"

        await pilot.press("escape", "n", "enter")  # instância nova (modal de nome)
        await pilot.pause()
        await pilot.press("i", *"blocks", "enter")  # resposta com [ Prompt 1 ] [ Prompt 2 ]
        await app.workers.wait_for_complete()
        await pilot.pause()
        await pilot.press("escape")
        for view in ("terminal", "diff", "settings"):
            app.query_one(FolderTabs).select(view)
            await pilot.pause()
            check_everything(app, f"{lang} {size} {view}")

        await pilot.press("ctrl+b")  # compact mostra a sidebar; wide/medium escondem
        await pilot.pause()
        check_everything(app, f"{lang} {size} sidebar toggled")


@pytest.mark.parametrize("lang", ["zh", "ja", "ko", "de", "ru", "pt"])
@pytest.mark.parametrize("size", list(SIZES), ids=[f"{w}x{h}" for w, h in SIZES])
async def test_empty_state_and_dialogs_fit(lang, size):
    app = make_app(language=lang)
    async with app.run_test(size=size) as pilot:
        await pilot.pause()
        assert_render_fits(app.query_one(Banner), f"{lang} {size}")
        assert_inside_screen(app, f"{lang} {size} empty")
        await pilot.press("n")  # modal de nome
        await pilot.pause()
        assert_inside_screen(app, f"{lang} {size} name modal")
        await pilot.press("escape", "question_mark")
        await pilot.pause()
        assert_inside_screen(app, f"{lang} {size} help")
