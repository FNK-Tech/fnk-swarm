"""Regra do Ponytail: opcional por agente, só para as instâncias."""

from __future__ import annotations

import pytest

from fnk_swarm.core import ponytail
from fnk_swarm.core.config import AppConfig, load_config
from fnk_swarm.core.i18n import LANGUAGES, t
from fnk_swarm.core.ponytail import PONYTAIL_RULE
from fnk_swarm.core.prompts import with_rule
from fnk_swarm.widgets import FolderTabs, SettingsView

from .conftest import WIDE, log_text, make_app
from .test_layout_i18n import check_everything
from .test_orchestrator_rule import recorder, ruled, send  # noqa: F401  (fixture)


def test_license_notice_goes_with_the_text():
    assert "Copyright (c) 2026 DietrichGebert" in ponytail.__doc__
    assert AppConfig().ponytail_agents == ()
    assert AppConfig.from_dict({"ponytail_agents": "claude"}).ponytail_agents == ()


async def test_only_instances_of_marked_agents_get_it_once(recorder):  # noqa: F811
    app = recorder.app("keeps", orchestrator_prompt="RULE", ponytail_agents=["keeps"],
                       token_saver_agents=["keeps"])
    saver = t("token_saver.rule", "en")
    async with app.run_test(size=WIDE) as pilot:
        await send(app, pilot, "orquestre")
        assert recorder.inputs == [ruled("RULE", "orquestre", saver)]
        session = await app.add_session(agent="keeps", prompt="um")
        await app.workers.wait_for_complete()
        await pilot.pause()
        await app.panel_for(session).send("dois")
        await app.workers.wait_for_complete()
        assert recorder.inputs[1:] == [with_rule("", "um", saver, PONYTAIL_RULE), "dois"]
        assert "lazy senior" not in log_text(app.panel_for(session))
        await app.add_session(agent="plain", prompt="três")
        await app.workers.wait_for_complete()
        assert recorder.inputs[-1] == "três"


async def test_settings_switch_applies_on_save(tmp_path):
    app = make_app(tmp_path, persist=True)
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("comma")
        await pilot.pause()
        view = app.query_one(SettingsView)
        view.ponytail_switches["fake"].value = True
        await pilot.pause()
        assert app.config.ponytail_agents == ()
        view.action_save()
        await pilot.pause()
        assert app.config.ponytail_agents == ("fake",) and app.config.token_saver_agents == ()
        assert load_config(tmp_path / "config" / "config.json").ponytail_agents == ("fake",)
        view.query_one("#btn-restore").press()
        await pilot.pause()
        assert not any(s.value for s in view.ponytail_switches.values())


@pytest.mark.parametrize("lang", LANGUAGES)
async def test_switches_are_visible_and_fit(lang):
    app = make_app(language=lang)
    async with app.run_test(size=(44, 16)) as pilot:
        app.query_one(FolderTabs).select("settings")
        await pilot.pause()
        view = app.query_one(SettingsView)
        switch = view.ponytail_switches["fake"]
        switch.scroll_visible(animate=False)
        for _ in range(40):
            await pilot.pause(0.05)
            if view.region.contains_region(switch.region):
                break
        assert switch.region.height == 3 and view.region.contains_region(switch.region)
        check_everything(app, f"{lang} ponytail")
