"""Limite de uso: a instância pausa, guarda a conversa e retoma, em vez de ser recriada."""

from __future__ import annotations

import asyncio
import time

import pytest

from fnk_swarm.core import limits, results, spawn
from fnk_swarm.core.limits import LimitWatch
from fnk_swarm.core.models import SessionStatus
from fnk_swarm.core.results import Record

from .conftest import WIDE
from .test_results import board_app, cli, record_of, until  # noqa: F401 (fixture)

# Texto real das instâncias paradas em 15/12/2026.
REAL = "You've hit your 5-hour limit · resets 5:30pm (America/Sao_Paulo)"
ALLOWED = {"type": "rate_limit_event", "rate_limit_info": {
    "status": "allowed", "resetsAt": 1797445200, "rateLimitType": "five_hour",
    "unifiedWindows": {"five_hour": {"utilization": 0.7, "resetsAt": 1797445200},
                       "seven_day": {"utilization": 0.3, "resetsAt": 1797904800}}}}


def watch(*events) -> LimitWatch:
    seen = LimitWatch()
    for event in events:
        seen.feed(event)
    return seen


def test_limit_is_told_apart_from_other_errors():
    for text in (REAL, "You've hit your weekly limit · resets Mon", "Claude usage limit reached."):
        assert watch().hit(text) and watch(ALLOWED).hit(text)
    for text in ("API Error: 429 rate_limit_error", "API Error: boom", "", "the limit of 5 files"):
        assert not watch(ALLOWED).hit(text)
    assert watch({"rate_limit_info": {"status": "rejected"}}).hit("qualquer texto")
    assert not watch({"rate_limit_info": None}, {}).hit("x")


def test_reset_time_comes_from_the_window_that_was_hit():
    assert watch(ALLOWED).resets_at(REAL) == 1797445200
    assert watch(ALLOWED).resets_at("You've hit your weekly limit") == 1797904800
    rejected = {"rate_limit_info": {"status": "rejected", "resetsAt": 99}}
    assert watch(ALLOWED, rejected).resets_at(REAL) == 99
    assert watch().resets_at(REAL) is None
    assert watch({"rate_limit_info": {"status": "allowed", "resetsAt": 5}}).resets_at("weekly limit") is None
    for bad in ("5pm", True, -1, None):
        assert watch({"rate_limit_info": {"status": "rejected", "resetsAt": bad}}).resets_at(REAL) is None
    recovered = watch(rejected)
    recovered.clear()
    assert not recovered.hit("API Error: boom")


def test_result_explains_the_pause():
    text = results.render(Record(2, "api", "claude", "limit", text=REAL, resets_at=time.time() + 60))
    assert "resumes by itself after" in text and "fnk-swarm resume 2" in text and REAL in text
    assert "reset time unknown" in results.render(Record(2, "api", "claude", "limit"))
    assert len(limits.clock(time.time() + 3 * 86400)) > len(limits.clock(time.time() + 60))


async def test_pause_keeps_the_queue_and_resumes_in_the_same_conversation(board_app, monkeypatch):  # noqa: F811
    reset = time.time() + 3600
    monkeypatch.setenv("FAKE_RESETS_AT", str(reset))
    app = board_app()
    async with app.run_test(size=WIDE) as pilot:
        session = await app.add_session(title="api")
        panel = app.panel_for(session)
        await panel.send("quota")
        await until(lambda: record_of(app).state == "limit")
        assert session.status is SessionStatus.PAUSED and record_of(app).resets_at == reset
        conversation = session.agent_session
        code, text = await asyncio.to_thread(cli, "wait", "1")  # não fica preso por horas
        assert code == 0 and "paused by the usage limit" in text
        code, text = await asyncio.to_thread(cli, "send", "1", "--prompt", "recall")
        assert code == 0 and "queued for instance 1" in text
        code, text = await asyncio.to_thread(cli, "new", "--name", "api", "--prompt", "x")
        assert code == 2 and "not created" in text and len(app.instances) == 1  # nada de recriar

        await app.resume_due()
        assert session.runs == 1  # ainda não é hora
        monkeypatch.setattr("fnk_swarm.app.time.time", lambda: reset + limits.RESUME_GRACE + 1)
        await app.resume_due()
        await app.resume_due()  # a verificação seguinte não manda de novo
        await until(lambda: session.runs == 3 and record_of(app).state == "ok")
        assert session.agent_session == conversation
        reply = panel.last_reply()  # a mensagem que esperava rodou depois da retomada
        assert "recall: " in reply and "quota" in reply and "Continue the previous task" in reply
        await pilot.pause()


async def test_resume_by_command_and_without_a_reset_time(board_app):  # noqa: F811
    app = board_app()
    async with app.run_test(size=WIDE):
        session = await app.add_session(title="api")
        await app.panel_for(session).send("quota")
        await until(lambda: record_of(app).state == "limit")
        await app.resume_due()
        assert session.runs == 1 and record_of(app).resets_at is None  # hora desconhecida: só por comando
        assert await asyncio.to_thread(cli, "resume", "1") == (0, "resumed instance 1 · api\n")
        await until(lambda: record_of(app).state == "ok")
        code, text = await asyncio.to_thread(cli, "resume", "1")
        assert code == 2 and "not paused" in text
        assert (await asyncio.to_thread(cli, "resume", "5"))[0] == 2


def test_resume_request_is_validated(tmp_path):
    for raw in ({"type": "resume"}, {"type": "resume", "number": 0}, {"type": "resume", "number": "1"}):
        with pytest.raises(ValueError):
            spawn.parse(raw)
    with pytest.raises(ValueError):
        spawn.enqueue_resume(tmp_path, 1, owner=None)
