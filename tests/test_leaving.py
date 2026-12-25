"""Sair no meio de uma operação: nenhum erro, nada novo começa e nenhum worktree se perde.

São duas saídas. Com `exit()` (o `fnk-swarm` de verdade), o Textual passa a recusar widgets novos, para os workers e só
então desmonta a tela. No fim do `run_test()`, a tela some primeiro, de dentro para fora, com os workers ainda rodando.
"""

from __future__ import annotations

import asyncio
import threading

import pytest
from textual.css.query import NoMatches
from textual.events import Resize
from textual.geometry import Size
from textual.screen import Screen
from textual.widgets import ContentSwitcher

from fnk_swarm.core import worktree as wt
from fnk_swarm.core.models import Role
from fnk_swarm.widgets import AgentPanel, Sidebar
from fnk_swarm.widgets.agent_panel import SessionHeader
from fnk_swarm.widgets.sidebar import SessionItem

from .conftest import WIDE, make_app
from .test_results import board_app, until  # noqa: F401 (fixture)
from .test_worktree import data, git, repo, swarm  # noqa: F401 (fixture)


class HeldGit:
    """`wt.<name>` faz o trabalho de verdade, mas só devolve o resultado com o app já saindo."""

    def __init__(self, monkeypatch, name: str) -> None:
        self.monkeypatch, self.ready, self.go = monkeypatch, threading.Event(), threading.Event()
        work = getattr(wt, name)

        def held(*args):
            result = work(*args)
            self.ready.set()
            self.go.wait(20)
            return result
        monkeypatch.setattr(wt, name, held)

    async def leave(self, app, moment) -> None:
        """Sai e entrega o resultado em `moment`, segurando a saída até o app tratá-lo.

        "cancel": depois de o worker ser cancelado; "exit": entre o `exit()` e o fim da fila do app; uma classe:
        quando esse widget já perdeu os filhos, mas ainda está na tela.
        """
        await until(self.ready.is_set)

        async def deliver(*_) -> None:
            self.go.set()
            await until(lambda: not any(w.group == "worktree" for w in app.workers))

        async def exit_and_deliver() -> None:
            app.exit()
            await deliver()
            left.set()

        left = asyncio.Event()
        if moment == "cancel":
            app.exit()
            await until(lambda: not app.is_running)
            self.go.set()
        elif moment == "exit":
            app.call_later(exit_and_deliver)
            await left.wait()
        else:
            self.monkeypatch.setattr(moment, "on_unmount", deliver, raising=False)


def leave_after(monkeypatch, app, owner: type, method: str, *, gone: bool = False) -> None:
    """O app começa a sair assim que `owner.method` termina. `gone`: a tela já foi desmontada."""
    original = getattr(owner, method)

    async def wrapper(self, *args, **kwargs):
        await original(self, *args, **kwargs)
        if gone:
            await app.query("#body").remove()
        else:
            app.exit()
    monkeypatch.setattr(owner, method, wrapper)


async def run_and_exit(app, steps) -> None:
    """Roda o app como o `fnk-swarm` de verdade, até `steps` chamar `exit()`."""
    async with asyncio.timeout(30):
        await app.run_async(headless=True, size=WIDE, auto_pilot=lambda _: steps())
    assert app.return_code == 0  # 1 é erro: ele iria para o terminal, com as variáveis locais


# ---------- worktree ----------


@pytest.mark.parametrize("moment", ["cancel", "exit", SessionItem, Screen])
async def test_worktree_created_while_leaving_is_kept(repo, data, monkeypatch, moment):  # noqa: F811
    """O worktree fica no disco, como o das instâncias que já estavam abertas, e o agente não começa."""
    removed: list[wt.Worktree] = []
    monkeypatch.setattr(wt, "remove", removed.append)
    held = HeldGit(monkeypatch, "create")
    app = swarm(repo, data)
    async with app.run_test(size=WIDE):
        session = await app.add_session(title="cedo", prompt="write")
        await held.leave(app, moment)
    (path,) = (data / "worktrees").resolve().glob("*/cedo")
    assert (path / "sub" / "a.txt").is_file() and removed == []
    assert "branch refs/heads/fnk/cedo" in git(repo, "worktree", "list", "--porcelain")
    assert session.messages == [] and not (path / "novo.txt").exists()


@pytest.mark.parametrize("moment", ["cancel", "exit", Screen])
async def test_pending_work_survives_a_delete_cut_by_the_exit(repo, data, monkeypatch, moment):  # noqa: F811
    app = swarm(repo, data)
    async with app.run_test(size=WIDE):
        await app.start_orchestrator()  # é nele que o `delete` avisa o que ficou
        session = await app.add_session(title="suja")
        await until(lambda: not session.is_busy)
        work = session.worktree.path / "novo.txt"
        work.write_text("trabalho", encoding="utf-8")
        held = HeldGit(monkeypatch, "remove")
        await app._delete_by_command(1)
        await held.leave(app, moment)
    assert work.read_text(encoding="utf-8") == "trabalho"
    assert "branch refs/heads/fnk/suja" in git(repo, "worktree", "list", "--porcelain")


# ---------- agentes e mensagens ----------


@pytest.mark.parametrize("agent", ["fake", "live"])
async def test_exit_with_the_agent_working(board_app, agent):  # noqa: F811
    app = board_app(agent)

    async def steps() -> None:
        panel = app.panel_for(await app.add_session())
        await panel.send("slow")
        await until(lambda: "slow" in panel.last_reply())
        app.exit()  # a vez é interrompida, e o painel ainda quer mostrar isso
    await run_and_exit(app, steps)
    assert [s.result.status for s in app.instances] == ["stopped"]


async def test_message_waiting_for_the_turn_is_not_delivered_while_leaving(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    async with app.run_test(size=WIDE):
        session = await app.add_session()
        ended, left, post = asyncio.Event(), asyncio.Event(), app.post_message

        def notice(message) -> bool:
            if isinstance(message, AgentPanel.StatusChanged) and session.result is not None:
                ended.set()
            return post(message)

        async def leave() -> None:  # ocupa a fila do app: o fim da vez já está nela quando a saída começa
            await ended.wait()
            app.exit()
            left.set()
        monkeypatch.setattr(app, "post_message", notice)
        await app.panel_for(session).send("oi")
        await app._deliver(session, "depois")
        app.call_later(leave)
        await left.wait()
    assert [m.content for m in session.messages if m.role is Role.USER] == ["oi"]


# ---------- criação ----------


@pytest.mark.parametrize(("owner", "method"), [
    (None, ""), (SessionHeader, "mount"), (ContentSwitcher, "mount"), (Sidebar, "add_session")])
async def test_exit_in_the_middle_of_a_creation(repo, data, monkeypatch, owner, method):  # noqa: F811
    """Antes de tudo, com o painel sendo montado, depois do painel e depois do item da sidebar."""
    started: list[tuple] = []
    monkeypatch.setattr(wt, "create", lambda *args: started.append(args))
    app = swarm(repo, data)

    async def steps() -> None:
        if owner is None:
            app.exit()
        else:
            leave_after(monkeypatch, app, owner, method)
        await app.add_session(title="tarde", prompt="write")
    await run_and_exit(app, steps)
    assert started == [] and [s.messages for s in app.instances] == [[]]  # nem o git nem o agente começaram


@pytest.mark.parametrize("gone", [False, True])
async def test_leaving_in_the_middle_of_the_automatic_sends(monkeypatch, gone):
    app = make_app(auto_start_orchestrator=True)
    async with app.run_test(size=WIDE):
        leave_after(monkeypatch, app, Sidebar, "add_session", gone=gone)
        await app._send_from_reply("```send new um\noi\n```\n```send 9\noi\n```")
        assert app.leaving and [s.messages for s in app.instances] == [[]]


@pytest.mark.parametrize("focus_input", [False, True])
async def test_what_was_scheduled_finds_the_screen_gone(focus_input):
    """O foco volta "depois de redesenhar": numa máquina lenta, a saída chega antes."""
    app = make_app(auto_start_orchestrator=True)
    async with app.run_test(size=WIDE) as pilot:
        await app.query("#body").remove()
        app.call_after_refresh(app._focus_workspace, focus_input)
        app.post_message(Resize(Size(80, 24), Size(80, 24)))
        await pilot.pause()
        assert app.leaving


async def test_with_the_app_open_a_missing_widget_is_still_an_error(tmp_path):
    app = make_app(tmp_path)
    async with app.run_test(size=WIDE):
        with pytest.raises(NoMatches), app._until_leaving():
            app.query_one("#nao-existe")
