"""Custo visível: cabeçalho da sessão e `fnk-swarm cost`."""

from __future__ import annotations

import asyncio

from rich.cells import cell_len
from textual.widgets import Label

from fnk_swarm.core import results
from fnk_swarm.core.results import Spent

from .conftest import FORKS, WIDE, make_config
from .test_results import board_app, cli, until  # noqa: F401 (fixture)


async def finished(app, session, text: str) -> None:
    runs = session.runs
    await app.panel_for(session).send(text)
    await until(lambda: session.runs > runs and not session.is_busy)


async def test_cost_adds_up_per_session_and_survives_a_delete(board_app):  # noqa: F811
    app = board_app(auto_start_orchestrator=True)
    async with app.run_test(size=WIDE) as pilot:
        assert "nothing spent" in (await asyncio.to_thread(cli, "cost"))[1]
        session = await app.add_session(title="api")
        await finished(app, session, "um")
        await finished(app, session, "dois")  # o agente informa 0.25 e depois 0.50, acumulado
        assert session.cost == 0.5 and session.usage["cache_read_input_tokens"] == 200
        app.panel_for(session)._retire_live()
        await finished(app, session, "três")  # processo novo, mesma conversa: a conta continua
        assert session.cost == 0.75
        header = app.panel_for(session).query_one("#session-info", Label)
        assert str(header.render()).endswith("$0.75")
        await finished(app, app.orchestrator, "oi")
        await pilot.pause()
        code, text = await asyncio.to_thread(cli, "cost")
        assert code == 0 and "Orchestrator" in text and "1 · api" in text and "$1.00" in text.splitlines()[-1]
        assert [r.number for r in results.read_all(app.settings.data_dir, app.app_id)] == [1]
        await app.remove_session(session.id)
        text = (await asyncio.to_thread(cli, "cost"))[1]
        assert "deleted instances" in text and "1 · api" not in text and "$1.00" in text.splitlines()[-1]


async def test_seed_cost_is_counted_once(tmp_path, board_app):  # noqa: F811
    app = board_app()
    app.agent_specs, app.cwd = (FORKS,), tmp_path
    app.config = make_config(default_agent="forks")
    async with app.run_test(size=WIDE):
        sessions = [await app.add_session(worktree=False) for _ in range(2)]
        await until(lambda: not any(s.is_busy for s in sessions))
        for session in sessions:
            await finished(app, session, "oi")
            assert session.cost == 0.25  # o agente informou 0.50: 0.25 eram da semente
        # O fim da vez é publicado por mensagem, um pouco depois de a sessão ficar livre.
        await until(lambda: len(results.read_costs(app.settings.data_dir, app.app_id)) == 3)
        rows = results.read_costs(app.settings.data_dir, app.app_id)
        assert [r.name for r in rows] == ["1 · instance 1", "2 · instance 2", "shared context"]
        assert sum(r.cost for r in rows) == 0.75


def test_table_is_aligned_with_wide_names():
    rows = [Spent("1 · 日本語", {"input_tokens": 1234567}, 1.5), Spent("b", {}, 0.25)]
    lines = results.render_costs(rows).splitlines()
    assert len({cell_len(line) for line in lines}) == 1
    assert "1,234,567" in lines[1] and lines[-1].endswith("$1.75")
