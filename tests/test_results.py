"""Retorno das instâncias: o app publica o fim de cada vez e `fnk-swarm result` o lê."""

from __future__ import annotations

import asyncio
import io
import os
import time
from contextlib import redirect_stderr, redirect_stdout

import pytest

from fnk_swarm.app import FnkSwarmApp, main
from fnk_swarm.core import results, spawn
from fnk_swarm.core.config import Settings
from fnk_swarm.core.paths import results_dir
from fnk_swarm.core.results import Record

from .conftest import FAKE, LIVE, WIDE, make_config


@pytest.fixture
def board_app(tmp_path, monkeypatch):
    """App que publica resultados, com os comandos do terminal apontados para ele."""
    store = tmp_path / "store"
    store.mkdir()
    monkeypatch.setenv("FAKE_STORE", str(store))
    data = tmp_path / "data"

    def factory(agent: str = "live", **config) -> FnkSwarmApp:
        app = FnkSwarmApp(Settings(data_dir=data), make_config(default_agent=agent, **config),
                          agents=(LIVE, FAKE), poll_spawn=True)
        monkeypatch.setenv("FNK_SWARM_DATA_DIR", str(data))
        monkeypatch.setenv(spawn.OWNER_ENV, app.app_id)
        return app
    return factory


async def until(condition, timeout: float = 20) -> None:
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.02)


def cli(*argv: str) -> tuple[int, str]:
    """(código, stdout + stderr): com o app aberto, o Textual fica com o stdout do processo."""
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out), pytest.raises(SystemExit) as exc:
        main(list(argv))
    return exc.value.code, out.getvalue()


def record_of(app, number: int = 1) -> Record | None:
    return results.read(app.settings.data_dir, app.app_id, number)


async def test_result_text_status_and_usage_are_published(board_app):
    app = board_app()
    async with app.run_test(size=WIDE):
        session = await app.add_session(title="api")
        assert record_of(app).state == "idle"
        assert cli("result", "1") == (0, "## 1 · api (live): no task yet\n")
        await app.panel_for(session).send("oi")
        await until(lambda: record_of(app).state == "ok")
        record = record_of(app)
        assert (record.text, record.turn, record.usage["cache_read_input_tokens"]) == ("ok", 1, 100)
        assert cli("result", "1") == (0, "## 1 · api (live): done\nok\n")
        app.rename_session(session.id, "novo")
        assert record_of(app).name == "novo"
        code, text = cli("result", "1", "9")
        assert code == 2 and "## 1 · novo" in text and "there is no instance 9" in text
        await app.remove_session(session.id)
        assert record_of(app) is None
    assert not results.is_open(app.settings.data_dir, app.app_id)  # o app fechou
    code, text = cli("result", "1")
    assert code == 2 and "no FNK Swarm is running" in text


async def test_running_then_error_and_stopped(board_app):
    app = board_app()
    async with app.run_test(size=WIDE) as pilot:
        session = await app.add_session()
        panel = app.panel_for(session)
        await panel.send("error")
        await until(lambda: record_of(app).state == "error")
        assert record_of(app).text == "API Error: boom"
        await panel.send("die")
        await until(lambda: record_of(app).turn == 2 and record_of(app).state == "error")
        assert "die" in record_of(app).text  # sem `result`: o que o agente chegou a dizer
        await panel.send("slow")
        await until(lambda: record_of(app).state == "running" and "live: slow" in panel.last_reply())
        panel.cancel_run()
        await until(lambda: record_of(app).state == "stopped")
        await pilot.pause()


async def test_agent_without_stream_json_and_turn_started_by_the_agent(board_app):
    app = board_app("fake")
    async with app.run_test(size=WIDE):
        plain = await app.add_session()
        await app.panel_for(plain).send("blocks")
        await until(lambda: record_of(app).state == "ok")
        assert "Implemente o login" in record_of(app).text and not record_of(app).usage
        await app.panel_for(plain).send("fail")
        await until(lambda: record_of(app).state == "error")
        live = await app.add_session(agent="live")
        await app.panel_for(live).send("bg")
        await until(lambda: record_of(app, 2).text == "unsolicited answer")  # o fim de verdade


def test_summary_keeps_both_ends_and_full_has_everything():
    text = "INICIO " + "x" * 5000 + " FIM"
    record = Record(3, "n", "claude", "ok", text=text)
    short = results.render(record)
    assert "INICIO" in short and short.endswith("FIM") and "fnk-swarm result 3 --full" in short
    assert len(short) < results.SUMMARY_CHARS + 200
    assert results.render(record, full=True).endswith(text)


def test_bad_files_and_ids(tmp_path, monkeypatch):
    results.open_board(tmp_path, "app")
    folder = results_dir(tmp_path) / "app"
    (folder / "1.json").write_text("{", encoding="utf-8")
    (folder / "2.json").write_text('{"number": 2}', encoding="utf-8")
    (folder / "3.json").write_text('{"number": 3, "name": "a", "agent": "b", "state": "ok", "novo": 1}',
                                   encoding="utf-8")
    assert [r.number for r in results.read_all(tmp_path, "app")] == [3]
    monkeypatch.setenv("FNK_SWARM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv(spawn.OWNER_ENV, "../x")
    code, text = cli("result", "1")
    assert code == 2 and "invalid app id" in text


def test_folder_of_a_crashed_app_is_removed_later(tmp_path):
    results.open_board(tmp_path, "old")
    results.open_board(tmp_path, "recent")
    past = time.time() - results.STALE_SECONDS - 60
    os.utime(results_dir(tmp_path) / "old", (past, past))
    results.open_board(tmp_path, "new")
    assert {p.name for p in results_dir(tmp_path).iterdir()} == {"recent", "new"}


def test_usage_ignores_invalid_values():
    assert results.read_usage({"usage": {"input_tokens": 3, "output_tokens": "x"}}) == {
        "input_tokens": 3, "output_tokens": 0, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
    assert sum(results.read_usage({}).values()) == 0
