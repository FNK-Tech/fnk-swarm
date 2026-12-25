from __future__ import annotations

import json

import pytest
from textual.widgets import Input, Select, Switch

from fnk_swarm.core.config import AppConfig
from fnk_swarm.core.i18n import default_orchestrator_prompt, t
from fnk_swarm.widgets import SettingsView

from .conftest import WIDE, make_app
from .test_claude_session import until


async def open_settings(app, pilot) -> SettingsView:
    await pilot.press("comma")
    await pilot.pause()
    return app.query_one(SettingsView)


async def test_preset_applies_accent_live_and_persists(tmp_path):
    app = make_app(tmp_path, persist=True)
    async with app.run_test(size=WIDE) as pilot:
        view = await open_settings(app, pilot)
        workspace = app.query_one("#workspace")
        assert workspace.styles.border_left[1].hex == "#FF9900"
        view.query_one("#set-theme", Select).value = "terminal-green"
        view.action_save()
        await pilot.pause()
        assert app.accent == "#00E58A"
        assert workspace.styles.border_left[1].hex == "#00E58A"
        saved = json.loads((tmp_path / "config" / "config.json").read_text(encoding="utf-8"))
        assert saved["theme_preset"] == "terminal-green"


async def test_custom_accent_validated(tmp_path):
    app = make_app(tmp_path, persist=True)
    async with app.run_test(size=WIDE) as pilot:
        view = await open_settings(app, pilot)
        view.query_one("#set-theme", Select).value = "custom"
        view.query_one("#set-accent", Input).value = "laranja"
        view.action_save()
        await pilot.pause()
        assert app.accent == "#FF9900"  # inválido: nada salvo
        assert not (tmp_path / "config" / "config.json").exists()
        view.query_one("#set-accent", Input).value = "#ff5500"
        view.action_save()
        await pilot.pause()
        assert app.accent == "#FF5500"
        assert app.query_one("#workspace").styles.border_left[1].hex == "#FF5500"


async def test_language_and_mode_change_syncs_default_prompt():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        view = await open_settings(app, pilot)
        area = view.prompt_area
        assert area.text == default_orchestrator_prompt("en", "guided")
        view.query_one("#set-language", Select).value = "fr"
        await pilot.pause()
        assert area.text == default_orchestrator_prompt("fr", "guided")
        view.query_one("#set-mode", Select).value = "autonomous"
        await pilot.pause()
        assert area.text == default_orchestrator_prompt("fr", "autonomous")
        area.text = "Meu prompt próprio ◆"
        view.query_one("#set-language", Select).value = "ko"
        await pilot.pause()
        assert area.text == "Meu prompt próprio ◆"  # customizado: preservado
        view.query_one("#btn-restore").press()
        await pilot.pause()
        assert area.text == default_orchestrator_prompt("en", "guided")
        # depois de restaurar, o prompt volta a acompanhar idioma e modo
        view.query_one("#set-language", Select).value = "ko"
        view.query_one("#set-mode", Select).value = "autonomous"
        await pilot.pause()
        assert area.text == default_orchestrator_prompt("ko", "autonomous")
        view.query_one("#set-autostart", Switch).value = False
        view.action_save()
        await pilot.pause()
        assert app.language == "ko"
        assert app.config.orchestrator_mode == "autonomous"
        assert app.config.auto_start_orchestrator is False
        assert app.config.orchestrator_prompt == default_orchestrator_prompt("ko", "autonomous")
        assert str(view.query_one("#settings-title").render()) == "설정"


@pytest.mark.parametrize("installed", ["opencode", None])
async def test_restore_resets_every_field_only_after_save(tmp_path, monkeypatch, installed):
    monkeypatch.setattr("fnk_swarm.widgets.settings_view.first_available_agent", lambda: installed)
    defaults = AppConfig().to_dict()
    expected = {**defaults, "default_agent": installed or defaults["default_agent"]}
    path = tmp_path / "config" / "config.json"
    app = make_app(tmp_path, persist=True)
    async with app.run_test(size=WIDE) as pilot:
        view = await open_settings(app, pilot)
        view.query_one("#set-language", Select).value = "pt"
        view.query_one("#set-theme", Select).value = "custom"
        view.query_one("#set-accent", Input).value = "#FF5500"
        view.query_one("#set-response", Input).value = "#00E58A"
        view.query_one("#set-agent", Select).value = "ghost"
        view.query_one("#set-autostart", Switch).value = False
        view.query_one("#set-updates", Switch).value = False
        view.query_one("#set-share", Switch).value = False
        view.query_one("#set-light", Switch).value = False
        view.query_one("#set-permissions", Select).value = "edits"
        view.query_one("#set-autosend", Switch).value = True
        view.saver_switches["fake"].value = True
        view.ponytail_switches["fake"].value = True
        view.query_one("#set-mode", Select).value = "autonomous"
        view.prompt_area.text = "Meu prompt próprio ◆"
        view.action_save()
        await pilot.pause()
        changed = app.config.to_dict()
        # campo novo em AppConfig tem de entrar neste teste
        assert [k for k in defaults if changed[k] == defaults[k]] == []
        title = view.query_one("#settings-title")
        workspace = app.query_one("#workspace")
        assert str(title.render()) == t("settings.title", "pt")

        # Select.Changed ainda na fila quando o botão age: não pode trocar o prompt restaurado
        view.query_one("#set-language", Select).value = "ko"
        view.query_one("#set-mode", Select).value = "guided"
        view.query_one("#btn-restore").press()
        await pilot.pause()
        assert view.collect().to_dict() == expected
        # nada aplicado nem gravado até salvar
        assert app.config.to_dict() == changed
        assert json.loads(path.read_text(encoding="utf-8")) == changed
        assert workspace.styles.border_left[1].hex == "#FF5500"
        assert str(title.render()) == t("settings.title", "pt")

        view.query_one("#btn-save").press()
        # Pressed -> Saved -> app: numa máquina lenta um pause() só não cobre a cadeia toda
        await until(lambda: app.config.to_dict() == expected)
        assert json.loads(path.read_text(encoding="utf-8")) == expected
        assert workspace.styles.border_left[1].hex == AppConfig().accent
        assert str(title.render()) == t("settings.title", "en")


async def test_settings_lists_agents_and_marks_missing():
    app = make_app()
    async with app.run_test(size=WIDE) as pilot:
        view = await open_settings(app, pilot)
        options = dict((value, str(label)) for label, value in view.query_one("#set-agent", Select)._options)
        assert options["fake"] == "fake"
        assert options["ghost"] == "ghost (not found)"
