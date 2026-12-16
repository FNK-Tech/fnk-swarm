"""A resposta do agente tem cor própria, configurável ao vivo nas Settings."""

from __future__ import annotations

import json

from textual.widgets import Input

from fnk_swarm.core.config import DEFAULT_RESPONSE_COLOR, AppConfig
from fnk_swarm.styles.theme import TOKENS
from fnk_swarm.widgets import SettingsView

from .conftest import WIDE, make_app, new_instance
from .test_claude_session import until


def colors_of(app, needle: str) -> set[str]:
    """Cores em que `needle` aparece desenhado na tela."""
    found = set()
    for strip in app.screen._compositor.render_strips():
        if needle in strip.text:
            found |= {s.style.color.get_truecolor().hex.upper() for s in strip
                      if s.text.strip() and s.text.strip() in needle and s.style and s.style.color}
    return found


def test_default_differs_from_the_rest_and_invalid_falls_back():
    assert AppConfig().response_color not in {TOKENS[k] for k in ("text", "text-soft", "text-muted", "primary")}
    assert AppConfig.from_dict({"response_color": "azul"}).response_color == DEFAULT_RESPONSE_COLOR
    assert AppConfig.from_dict({"response_color": "#00e58a"}).response_color == "#00E58A"


async def test_reply_color_changes_live_and_rejects_invalid(tmp_path):
    app = make_app(tmp_path, persist=True)
    async with app.run_test(size=WIDE) as pilot:
        await new_instance(pilot)
        await pilot.press(*"oi", "enter")
        await until(lambda: "done" in app.active_panel().last_reply())
        await pilot.pause()
        assert colors_of(app, "fake: oi") == {DEFAULT_RESPONSE_COLOR}
        assert DEFAULT_RESPONSE_COLOR not in colors_of(app, "❯ oi")

        view = app.query_one(SettingsView)
        field = view.query_one("#set-response", Input)
        field.value = "azul"
        view.action_save()
        await pilot.pause()
        assert app.config.response_color == DEFAULT_RESPONSE_COLOR
        field.value = "#00e58a"
        view.action_save()
        await pilot.pause()
        await pilot.pause()
        assert colors_of(app, "fake: oi") == {"#00E58A"}  # a resposta já mostrada também
        saved = json.loads((tmp_path / "config" / "config.json").read_text(encoding="utf-8"))
        assert saved["response_color"] == "#00E58A"
