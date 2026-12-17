"""Economia de tokens: regra enviada com o pedido só aos agentes marcados nas Settings."""

from __future__ import annotations

import json

import pytest

from fnk_swarm.core.config import AppConfig, load_config, save_config
from fnk_swarm.core.i18n import command_rules, LANGUAGES, t
from fnk_swarm.core.prompts import with_rule
from fnk_swarm.widgets import FolderTabs, SettingsView

from .conftest import WIDE, log_text, make_app
from .test_layout_i18n import SIZES, check_everything
from .test_orchestrator_rule import recorder, ruled, send  # noqa: F401  (fixture)

SAVER = t("token_saver.rule", "en")


def test_config_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    assert AppConfig().token_saver_agents == ()
    config = AppConfig(token_saver_agents=("claude", "aider"))
    save_config(config, path)
    assert json.loads(path.read_text(encoding="utf-8"))["token_saver_agents"] == ["claude", "aider"]
    assert load_config(path) == config
    assert config.with_changes(language="pt").token_saver_agents == ("claude", "aider")


@pytest.mark.parametrize("value", [None, True, 3, "claude", {"claude": True}, ["claude", 1], ["claude", " "]])
def test_invalid_config_is_off(value):
    assert AppConfig.from_dict({"token_saver_agents": value}).token_saver_agents == ()


def test_config_names_are_stripped_and_unique():
    raw = {"token_saver_agents": [" claude ", "claude", "codex"]}
    assert AppConfig.from_dict(raw).token_saver_agents == ("claude", "codex")


@pytest.mark.parametrize("marked", [(), ("plain",), ("plain", "keeps"), ("plain", "keeps", "keeps2", "arg")])
async def test_only_marked_agents_get_the_rule(recorder, marked):  # noqa: F811
    app = recorder.app("plain", auto_start_orchestrator=False, token_saver_agents=list(marked))
    async with app.run_test(size=WIDE) as pilot:
        for agent in ("plain", "keeps", "keeps2", "arg"):
            session = await app.add_session(agent=agent, prompt="oi")
            await app.workers.wait_for_complete()
            await pilot.pause()
            args, stdin = recorder.calls[-1]
            got = args[-1] if agent == "arg" else stdin
            assert got == (with_rule("", "oi", SAVER) if agent in marked else "oi")
            # Tela e histórico: só o texto do usuário.
            assert session.messages[0].content == "oi"
            text = log_text(app.panel_for(session))
            assert "❯ oi" in text and "token_saving" not in text and SAVER not in text


async def test_kept_conversation_gets_each_rule_once(recorder):  # noqa: F811
    app = recorder.app("keeps", orchestrator_prompt="RULE")
    async with app.run_test(size=WIDE) as pilot:
        await send(app, pilot, "um")
        app.update_config(app.config.with_changes(token_saver_agents=["keeps"]))
        for text in ("dois", "três"):
            await send(app, pilot, text)
        app.update_config(app.config.with_changes(language="pt"))  # muda o texto das duas regras
        await send(app, pilot, "quatro")
        app.update_config(app.config.with_changes(token_saver_agents=[]))
        await send(app, pilot, "cinco")
        assert recorder.inputs == [
            ruled("RULE", "um"), with_rule("", "dois", SAVER), "três",
            ruled("RULE", "quatro", t("token_saver.rule", "pt"), lang="pt"), "cinco",
        ]


async def test_both_rules_go_together_and_again_after_failure(recorder):  # noqa: F811
    app = recorder.app("keeps", orchestrator_prompt="RULE", token_saver_agents=["keeps"])
    async with app.run_test(size=WIDE) as pilot:
        for text in ("fail", "de novo", "mais"):
            await send(app, pilot, text)
        assert recorder.inputs == [ruled("RULE", "fail", SAVER), ruled("RULE", "de novo", SAVER), "mais"]
        assert recorder.inputs[0] == (
            f"<orchestrator_rules>\nRULE\n\n{command_rules('en', 'guided')}\n\n{t('orchestrator.no_instances', 'en')}\n</orchestrator_rules>\n\n"
            f"<token_saving_rules>\n{SAVER}\n</token_saving_rules>\n\n"
            "<user_request>\nfail\n</user_request>")


async def test_without_continuity_rule_follows_config_every_time(recorder):  # noqa: F811
    app = recorder.app("plain", orchestrator_prompt="RULE", token_saver_agents=["plain"])
    async with app.run_test(size=WIDE) as pilot:
        for text in ("um", "dois"):
            await send(app, pilot, text)
        app.update_config(app.config.with_changes(token_saver_agents=[]))
        await send(app, pilot, "três")
        assert recorder.inputs == [
            ruled("RULE", "um", SAVER), ruled("RULE", "dois", SAVER), ruled("RULE", "três")]


async def test_settings_switches_by_keyboard_apply_on_save(tmp_path):
    app = make_app(tmp_path, persist=True, token_saver_agents=["/opt/meu agente [x]"])
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("comma")
        await pilot.pause()
        view = app.query_one(SettingsView)
        assert list(view.saver_switches) == ["fake", "ghost", "/opt/meu agente [x]"]
        assert [s.value for s in view.saver_switches.values()] == [False, False, True]
        view.saver_switches["ghost"].focus()
        await pilot.press("enter", "shift+tab", "enter")  # marca ghost, volta para fake e marca
        await pilot.pause()
        assert app.config.token_saver_agents == ("/opt/meu agente [x]",)  # nada antes de salvar
        await pilot.press("ctrl+s")
        await pilot.pause()
        everyone = ("fake", "ghost", "/opt/meu agente [x]")
        assert app.config.token_saver_agents == everyone
        assert load_config(tmp_path / "config" / "config.json").token_saver_agents == everyone
        view.query_one("#btn-restore").press()
        await pilot.pause()
        assert not any(s.value for s in view.saver_switches.values())
        assert app.config.token_saver_agents == everyone
        view.action_save()
        await pilot.pause()
        assert app.config.token_saver_agents == ()


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("size", list(SIZES), ids=[f"{w}x{h}" for w, h in SIZES])
async def test_switches_are_visible_and_fit(lang, size):
    app = make_app(language=lang, token_saver_agents=["um-agente-com-nome-muito-comprido-mesmo-para-a-tela"])
    async with app.run_test(size=size) as pilot:
        app.query_one(FolderTabs).select("settings")
        await pilot.pause()
        view = app.query_one(SettingsView)
        for switch in view.saver_switches.values():
            switch.scroll_visible(animate=False)
            for _ in range(40):  # a rolagem só vale após o próximo layout: no CI do Windows pode atrasar
                await pilot.pause(0.05)
                if view.region.contains_region(switch.region):
                    break
            assert switch.region.height == 3 and switch.region.width > 0
            assert view.region.contains_region(switch.region), f"{lang} {size} {switch.region}"
        check_everything(app, f"{lang} {size} token saver")
