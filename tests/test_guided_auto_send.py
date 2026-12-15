"""Guiado com envio automático: os blocos ```send da resposta do Orquestrador vão para as instâncias."""

from __future__ import annotations

import json
import sys

import pytest
from textual.widgets import Switch

from fnk_swarm.app import MAX_SENDS_PER_REPLY, FnkSwarmApp, turn_reply
from fnk_swarm.core.agents import AgentSpec
from fnk_swarm.core.config import AppConfig, Settings, load_config
from fnk_swarm.core.i18n import LANGUAGES, default_orchestrator_prompt, t
from fnk_swarm.core.models import SessionStatus
from fnk_swarm.core.prompts import SendBlock, extract_code_blocks, extract_sends
from fnk_swarm.widgets import FolderTabs, SettingsView

from .conftest import WIDE, log_text, make_app, make_config
from .test_layout_i18n import SIZES, check_everything
from .test_worktree import repo  # noqa: F401  (fixture)

# Responde com o próprio pedido (é o teste que escreve os blocos). "hold" espera o arquivo `release`
# surgir na pasta; "fail" sai com 3.
ECHO_SCRIPT = """\
import sys, time
from pathlib import Path
prompt = sys.stdin.buffer.read().decode("utf-8").split("<user_request>")[-1].replace("</user_request>", "").strip()
print(prompt, flush=True)
while "hold" in prompt and not Path(sys.argv[1]).exists():
    time.sleep(0.02)
sys.exit(3 if "fail" in prompt else 0)
"""

# Processo vivo que, depois de responder, começa sozinho uma vez com um bloco ```send.
UNSOLICITED_SCRIPT = """\
import json, sys
def emit(**event):
    print(json.dumps(event), flush=True)
def say(text, **ids):
    emit(type="assistant", message={"content": [{"type": "text", "text": text}]}, **ids)
for line in sys.stdin:
    uid = json.loads(line)["uuid"]
    ids = {"user_message_uuid": uid, "user_message_uuids": [uid]}
    emit(type="command_lifecycle", state="started", command_uuid=uid)
    say("asked answer", **ids)
    emit(type="result", is_error=False, subtype="success", result="ok", **ids)
    say("```send 1\\nUNSOLICITED\\n```")
    emit(type="result", is_error=False, subtype="success", result="x", origin={"kind": "task-notification"})
"""


def block(target: str, text: str) -> str:
    return f"```send {target}\n{text}\n```"


@pytest.fixture
def make(tmp_path):
    def factory(*, cwd=None, agent="echo", **config) -> FnkSwarmApp:
        agents = (AgentSpec("echo", sys.executable, ("-c", ECHO_SCRIPT, str(tmp_path / "release"))),
                  AgentSpec("bg", sys.executable, ("-c", UNSOLICITED_SCRIPT), live_args=("--live",)))
        base = {"auto_start_orchestrator": True, "guided_auto_send": True, "default_agent": agent}
        return FnkSwarmApp(settings=Settings(data_dir=tmp_path / "data"), config=make_config(**{**base, **config}),
                           agents=agents, cwd=cwd)
    return factory


async def until(pilot, condition) -> None:
    for _ in range(400):
        if condition():
            return
        await pilot.pause(0.05)
    raise AssertionError("condição não atingida")


async def settle(app, pilot) -> None:
    """Espera as vezes em curso e o que elas disparam."""
    quiet = 0
    while quiet < 3:
        await app.workers.wait_for_complete()
        await pilot.pause(0.05)
        quiet = 0 if any(s.is_busy for s in app.sessions.values()) else quiet + 1


async def ask(app, pilot, *blocks: str) -> str:
    """Faz o Orquestrador responder com `blocks`; devolve o terminal dele."""
    panel = app.panel_for(app.orchestrator)
    await panel.send("\n\n".join(blocks))
    # A vez só começa no próximo passo do loop: espera o fim DESTA, não o da anterior.
    await until(pilot, lambda: (reply := turn_reply(app.orchestrator)) is not None
                and app._ended.get(app.orchestrator.id) is reply)
    await pilot.pause()
    return log_text(panel)


def tasks(session) -> list[str]:
    return [m.content for m in session.messages if m.role == "user"]


# ---------- extração ----------


def test_extract_sends():
    text = "\n".join([
        "Vou mandar:", "```send 2", "linha 1", "", "  linha 3 ✓", "```",
        "```text", "send 9", "```", "```", "nu", "```",
        "~~~send  new   auth api ", "中文", "~~~",
        "````send new", "use:", "```python", "x = 1", "```", "````",
        "```send", "a", "```", "```send 2 api", "b", "```", "```send 3", "", "```", "```sender 2", "c", "```",
    ])
    assert extract_sends(text) == [
        SendBlock("2", None, "linha 1\n\n  linha 3 ✓"), SendBlock("new", "auth api", "中文"),
        SendBlock("new", None, "use:\n```python\nx = 1\n```"),
        SendBlock("", None, "a"), SendBlock("2 api", None, "b"), SendBlock("3", None, ""),
    ]
    assert [s.number for s in extract_sends(text)] == [2, None, None, None, None, 3]


def test_unclosed_quoted_and_ambiguous_blocks():
    assert extract_sends("```send 1\npela metade") == []
    assert extract_code_blocks("```send 1\npela metade") == ["pela metade"]  # copiar segue igual
    assert extract_sends("````markdown\n```send 1\nexemplo\n```\n````") == []
    assert extract_sends("escreva ```send 1 e depois\n    ```send 1\n    x\n    ```") == []
    [cut] = extract_sends("```send 1\nrode:\n```bash\nls\n```\nresto\n```")
    assert cut.ambiguous


# ---------- configuração e regra ----------


def test_config_field(tmp_path):
    assert AppConfig().guided_auto_send is False
    for bad in (None, 1, "true", []):
        assert AppConfig.from_dict({"guided_auto_send": bad}).guided_auto_send is False
    on = AppConfig().with_changes(guided_auto_send=True)
    assert on.sends_automatically and on.orchestrator_prompt == AppConfig().orchestrator_prompt
    path = tmp_path / "config.json"
    path.write_text(json.dumps(on.to_dict()), encoding="utf-8")
    assert load_config(path) == on
    auto = on.with_changes(orchestrator_mode="autonomous", language="pt")
    assert auto.guided_auto_send and not auto.sends_automatically
    assert auto.orchestrator_prompt == default_orchestrator_prompt("pt", "autonomous")


@pytest.mark.parametrize("lang", LANGUAGES)
async def test_rule_has_the_format_only_when_on(make, lang):
    text = t("orchestrator.auto_send", lang)
    assert all(part in text for part in ("```send 2", "```send new", "```text"))
    assert extract_sends(text) == []  # um CLI que ecoa a regra não dispara envio
    app = make(language=lang, orchestrator_prompt="MINE")
    async with app.run_test(size=WIDE):
        await app.add_session(title="api")
        rule = app.orchestrator_rule()
        assert rule.startswith("MINE\n\n") and "- 1 · api (echo)" in rule and rule.endswith(f"\n\n{text}")
        assert app.config.orchestrator_prompt == "MINE"
        for off in ({"guided_auto_send": False}, {"orchestrator_mode": "autonomous"}):
            app.update_config(app.config.with_changes(guided_auto_send=True, orchestrator_mode="guided"))
            app.update_config(app.config.with_changes(**off))
            assert text not in app.orchestrator_rule()


# ---------- envio ----------


@pytest.mark.parametrize("config", [{"guided_auto_send": False}, {"orchestrator_mode": "autonomous"}])
async def test_off_sends_nothing(make, config):
    app = make(**config)
    async with app.run_test(size=WIDE) as pilot:
        one = await app.add_session(activate=False)
        await ask(app, pilot, block("1", "oi"), block("new", "oi"))
        assert tasks(one) == [] and app.instances == [one]
        # Ligar depois não envia a resposta velha, nem quando o status é publicado de novo.
        app.update_config(app.config.with_changes(guided_auto_send=True, orchestrator_mode="guided"))
        panel = app.panel_for(app.orchestrator)
        panel.post_message(panel.StatusChanged(app.orchestrator))
        await settle(app, pilot)
        assert tasks(one) == [] and app.instances == [one]


async def test_sends_once_with_full_text_on_both_terminals(make):
    app = make()
    message = "Implemente o login ✓\n\n" + "\n".join(f"passo {i} " + "x" * 150 for i in range(30))
    async with app.run_test(size=WIDE) as pilot:
        api = await app.add_session(title="api", activate=False)
        orch = app.panel_for(app.orchestrator)
        await settle(app, pilot)  # o foco da abertura (`call_after_refresh`) pode chegar depois
        orch.prompt_input.focus()
        await until(pilot, lambda: orch.prompt_input.has_focus)
        orch.prompt_input.value = "rascunho"
        shown = await ask(app, pilot, "```text\nsó copiar\n```", block("1", message), block("1", message))
        await settle(app, pilot)
        orch.post_message(orch.StatusChanged(app.orchestrator))  # ex.: troca do agente padrão
        await settle(app, pilot)
        assert tasks(api) == [message] and api.status is SessionStatus.READY
        assert f"{t('guided.sent', 'en', name='1 · api')}\n{message}" in shown
        assert f"{t('guided.from_orchestrator', 'en')}\n❯ {message}" in log_text(app.panel_for(api))
        assert app.active_session is app.orchestrator and orch.prompt_input.has_focus
        assert orch.prompt_input.value == "rascunho"
        assert len(tasks(app.orchestrator)) == 1  # a resposta da instância não volta


async def test_send_new_creates_instances(make, repo):  # noqa: F811
    app = make(cwd=repo)
    async with app.run_test(size=WIDE) as pilot:
        await ask(app, pilot, block("new auth  api", "um"), block("new", "dois"), block("1", "três"))
        await settle(app, pilot)
        one, two = app.instances
        assert (one.title, two.title) == ("auth api", "instance 2")
        assert one.worktree is not None and two.worktree is not None and one.agent == "echo"
        assert tasks(one) == ["um", "três"] and tasks(two) == ["dois"]
        assert app.active_session is app.orchestrator


async def test_busy_instance_queues_in_order(make, tmp_path):
    app = make()
    async with app.run_test(size=WIDE) as pilot:
        one = await app.add_session(prompt="hold", activate=False)
        await until(pilot, lambda: one.is_busy)
        shown = await ask(app, pilot, block("1", "a"), block("1", "b"))
        assert tasks(one) == ["hold"]
        for text in "ab":
            assert f"{t('guided.queued', 'en', name='instance 1')}\n{text}" in shown
        (tmp_path / "release").touch()
        await settle(app, pilot)
        assert tasks(one) == ["hold", "a", "b"]


@pytest.mark.parametrize("how", ["error", "esc", "delete", "off"])
async def test_queue_is_discarded_with_a_warning(make, tmp_path, how):
    app = make()
    async with app.run_test(size=WIDE) as pilot:
        one = await app.add_session(prompt="hold fail", activate=True)
        await until(pilot, lambda: one.is_busy)
        await ask(app, pilot, block("1", "a"), block("1", "b"))
        panel = app.panel_for(one)
        if how == "error":
            (tmp_path / "release").touch()
            await until(pilot, lambda: one.status is SessionStatus.ERROR)
        elif how == "esc":
            panel.focus_output()
            await pilot.pause()
            await pilot.press("escape")
        elif how == "delete":
            await app.remove_session(one.id)
        else:
            app.update_config(app.config.with_changes(guided_auto_send=False))
            (tmp_path / "release").touch()
        await settle(app, pilot)
        reason = {"error": "error", "esc": "stopped", "delete": "deleted", "off": "disabled"}[how]
        text = t("guided.discarded", "en", count=2, name="instance 1", reason=t(f"guided.reason_{reason}", "en"))
        assert tasks(one) == ["hold fail"] and app._outbox == {}
        assert log_text(app.panel_for(app.orchestrator)).count(text) == 1
        assert text in [n.message for n in app._notifications]
        if how != "delete":
            assert text in log_text(panel)


@pytest.mark.parametrize("how", ["error", "esc"])
async def test_failed_or_stopped_orchestrator_turn_sends_nothing(make, how):
    app = make()
    async with app.run_test(size=WIDE) as pilot:
        one = await app.add_session(activate=False)
        panel = app.panel_for(app.orchestrator)
        await panel.send(f"{block('1', 'x')}\n{'fail' if how == 'error' else 'hold'}")
        if how == "esc":
            await until(pilot, lambda: "```" in panel.last_reply())
            panel.focus_output()
            await pilot.pause()
            await pilot.press("escape")
        await until(pilot, lambda: not app.orchestrator.is_busy and app.orchestrator.runs)
        await settle(app, pilot)
        assert "```send 1" in panel.last_reply() and tasks(one) == []
        await ask(app, pilot, "sem blocos")  # a próxima vez não aproveita a resposta velha
        await settle(app, pilot)
        assert tasks(one) == []


async def test_bad_destination_empty_text_and_limit_are_warnings(make):
    app = make()
    async with app.run_test(size=WIDE) as pilot:
        one = await app.add_session(activate=False)
        shown = await ask(app, pilot, block("7", "x"), block("0", "x"), block("api", "x"), block("1", " "),
                          "```send 1\nrode\n```bash\nls\n```", "```")
        for key, target in (("no_target", "7"), ("no_target", "0"), ("no_target", "api"), ("empty", "1"),
                            ("ambiguous", "1")):
            assert t(f"guided.{key}", "en", target=target) in shown
        assert tasks(one) == [] and app.instances == [one]
        extra = 2
        shown = await ask(app, pilot, *(block("1", f"m{i}") for i in range(MAX_SENDS_PER_REPLY + extra)))
        assert t("guided.over_limit", "en", count=extra, limit=MAX_SENDS_PER_REPLY) in shown
        await settle(app, pilot)
        assert tasks(one) == [f"m{i}" for i in range(MAX_SENDS_PER_REPLY)]


async def test_unsolicited_turn_sends_nothing(make):
    app = make(agent="bg")
    async with app.run_test(size=WIDE) as pilot:
        one = await app.add_session(agent="echo", activate=False)
        panel = app.panel_for(app.orchestrator)
        await panel.send("oi")
        await until(pilot, lambda: "UNSOLICITED" in log_text(panel))
        panel.post_message(panel.StatusChanged(app.orchestrator))
        await settle(app, pilot)
        assert "asked answer" in log_text(panel) and tasks(one) == []


# ---------- Settings ----------


async def test_settings_switch_saves_and_restores(tmp_path):
    app = make_app(tmp_path, persist=True)
    async with app.run_test(size=WIDE) as pilot:
        await pilot.press("comma")
        await pilot.pause()
        view = app.query_one(SettingsView)
        switch = view.query_one("#set-autosend", Switch)
        assert not switch.value
        switch.focus()
        await pilot.press("enter", "ctrl+s")
        await pilot.pause()
        assert app.config.guided_auto_send
        assert load_config(tmp_path / "config" / "config.json").guided_auto_send
        view.query_one("#btn-restore").press()
        await pilot.pause()
        assert not switch.value and app.config.guided_auto_send  # só vale ao salvar


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("size", list(SIZES), ids=[f"{w}x{h}" for w, h in SIZES])
async def test_switch_is_visible_and_fits(lang, size):
    app = make_app(language=lang)
    async with app.run_test(size=size) as pilot:
        app.query_one(FolderTabs).select("settings")
        await pilot.pause()
        view = app.query_one(SettingsView)
        switch, label = view.query_one("#set-autosend"), view.query_one("#lbl-autosend")
        switch.scroll_visible(animate=False)
        for _ in range(40):
            await pilot.pause(0.05)
            if view.region.contains_region(switch.region):
                break
        assert view.region.contains_region(switch.region) and switch.region.height == 3
        assert label.region.width >= 10
        check_everything(app, f"{lang} {size} auto send")
