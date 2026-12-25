"""Retorno das instâncias: o app publica o fim de cada vez e `fnk-swarm result` o lê."""

from __future__ import annotations

import asyncio
import errno
import io
import os
import sys
import threading
import time
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from fnk_swarm.app import FnkSwarmApp
from fnk_swarm.cli import main
from fnk_swarm.core import results, spawn
from fnk_swarm.core.config import Settings
from fnk_swarm.core.paths import results_dir
from fnk_swarm.core.results import Record

from .conftest import FAKE, LIVE, WIDE, make_config
from .test_worktree import repo  # noqa: F401  (fixture)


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


async def test_an_idle_open_app_is_not_taken_for_a_crashed_one(board_app, tmp_path, monkeypatch):
    """Um app parado há dias não grava nada: o próximo que abria apagava a pasta dele, e os comandos paravam."""
    monkeypatch.setattr("fnk_swarm.app.RESUME_CHECK_SECONDS", 0.05)
    app, data = board_app(), tmp_path / "data"
    async with app.run_test(size=WIDE):
        await app.add_session(title="api", worktree=False)
        folder, past = results_dir(data) / app.app_id, time.time() - results.STALE_SECONDS - 60
        for path in (*folder.iterdir(), folder):
            os.utime(path, (past, past))
        await until(lambda: folder.stat().st_mtime > past + 60, 5)
        results.open_board(data, "outro")
        assert record_of(app).name == "api"


def test_result_and_merge_say_that_the_app_is_closing(tmp_path, monkeypatch):
    monkeypatch.setenv("FNK_SWARM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv(spawn.OWNER_ENV, "app")
    for command in ("result", "merge"):
        results.open_board(tmp_path, "app")
        assert cli(command, "1") == (2, "fnk-swarm: there is no instance 1.\n")
        with monkeypatch.context() as patch:  # fecha entre a abertura do comando e a leitura
            patch.setattr(results, "read", lambda *_: results.close_board(tmp_path, "app"))
            assert cli(command, "1") == (2, "fnk-swarm: no FNK Swarm is running in this folder.\n")


def test_usage_ignores_invalid_values():
    assert results.read_usage({"usage": {"input_tokens": 3, "output_tokens": "x"}}) == {
        "input_tokens": 3, "output_tokens": 0, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
    assert sum(results.read_usage({}).values()) == 0


# ---------- wait ----------


def publish(data, number: int, state: str, text: str = "") -> None:
    results.publish(data, "app", Record(number, f"n{number}", "claude", state, text=text))


def test_wait_blocks_until_every_target_finishes(tmp_path):
    results.open_board(tmp_path, "app")
    for number in (1, 2, 3):
        publish(tmp_path, number, "running")

    def work() -> None:
        time.sleep(0.15)
        publish(tmp_path, 1, "ok", "um")
        time.sleep(0.15)
        publish(tmp_path, 2, "error", "dois")

    thread = threading.Thread(target=work)
    thread.start()
    states, finished = results.wait(tmp_path, "app", [1, 2, 1, 9], timeout=10, poll=0.02)
    thread.join()
    assert finished and list(states) == [1, 2, 9] and states[9] is None
    assert (states[1].text, states[2].state) == ("um", "error")
    states, finished = results.wait(tmp_path, "app", timeout=0.1, poll=0.02)  # todas: a 3 ainda roda
    assert not finished and list(states) == [1, 2, 3]


def test_wait_any_returns_with_the_first_one(tmp_path, monkeypatch):
    results.open_board(tmp_path, "app")
    publish(tmp_path, 1, "ok", "antiga")
    publish(tmp_path, 2, "running")
    publish(tmp_path, 3, "running")
    threading.Timer(0.1, publish, (tmp_path, 3, "ok", "tres")).start()
    states, done = results.wait(tmp_path, "app", timeout=10, poll=0.02, first=True)  # sem números: só as ativas
    assert done and list(states) == [2, 3] and states[2].state == "running" and states[3].text == "tres"
    assert results.wait(tmp_path, "app", [2], timeout=0.05, poll=0.02, first=True)[1] is False
    publish(tmp_path, 2, "ok", "dois")
    monkeypatch.setenv("FNK_SWARM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv(spawn.OWNER_ENV, "app")
    assert cli("wait", "--any") == (0, "no instance is running.\n")


def test_wait_without_numbers_prints_only_the_new_answers(tmp_path, monkeypatch):
    monkeypatch.setenv("FNK_SWARM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv(spawn.OWNER_ENV, "app")
    results.open_board(tmp_path, "app")
    results.publish(tmp_path, "app", Record(1, "n1", "claude", "ok", text="resposta antiga",
                                            updated_at=time.time() - 3600))
    publish(tmp_path, 2, "running")
    publish(tmp_path, 3, "error", "falhou logo ao começar")
    threading.Timer(0.3, publish, (tmp_path, 2, "ok", "resposta nova")).start()
    code, text = cli("wait", "--timeout", "10")
    assert code == 0 and "resposta nova" in text and "falhou logo" in text  # a 3 acabou antes do `wait`
    assert "resposta antiga" not in text and "## 1 · n1 (claude): done" in text
    assert "resposta antiga" in cli("wait", "1")[1]  # pedida pelo número
    monkeypatch.setattr("fnk_swarm.cli.RECENT_SECONDS", 0)
    assert "resposta antiga" in cli("wait")[1]  # nenhuma novidade: mostra tudo


def test_refused_tools_are_counted():
    denied = [{"tool_name": "Bash"}, {"tool_name": "Write"}, {"tool_name": "Bash"}, {"tool_name": 3}, "x"]
    assert results.read_denied({"permission_denials": denied}) == "Bash ×2, Write"
    assert results.read_denied({}) == results.read_denied({"permission_denials": "x"}) == ""


def test_wait_ends_if_the_app_closes(tmp_path):
    results.open_board(tmp_path, "app")
    publish(tmp_path, 1, "running")
    threading.Timer(0.1, results.close_board, (tmp_path, "app")).start()
    with pytest.raises(ValueError, match="closed"):
        results.wait(tmp_path, "app", timeout=10, poll=0.02)


@pytest.mark.parametrize("value", ["-1", "x", "nan", "inf"])
def test_wait_rejects_bad_timeouts(value):
    assert cli("wait", "--timeout", value)[0] == 2


# ---------- o app grava enquanto o comando lê ----------


def denied(path) -> PermissionError:
    return PermissionError(errno.EACCES, "Permission denied", str(path))


@pytest.fixture
def held(monkeypatch):
    """Um leitor com o arquivo aberto: o Windows recusa trocá-lo ou apagá-lo. Nos outros sistemas, o teste recusa."""
    busy: set[str] = set()

    def refusing(real):
        def call(*args, **kwargs):  # replace(origem, destino) ou unlink(caminho)
            if Path(args[-1]).name in busy:
                raise denied(args[-1])
            return real(*args, **kwargs)
        return call

    if sys.platform != "win32":
        monkeypatch.setattr(os, "replace", refusing(os.replace))
        monkeypatch.setattr(os, "unlink", refusing(os.unlink))

    @contextmanager
    def hold(path: Path):
        with path.open(encoding="utf-8"):
            busy.add(path.name)
            try:
                yield
            finally:
                busy.discard(path.name)
    return hold


@pytest.fixture
def refuse_open(monkeypatch):
    """Recusa as próximas aberturas de um arquivo, como o Windows no instante em que o app o troca."""
    left: dict[str, float] = {}
    real = Path.open

    def opening(self, *args, **kwargs):
        if left.get(self.name, 0) > 0:
            left[self.name] -= 1
            raise denied(self)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", opening)
    return left


@pytest.mark.parametrize("numbers", [(), (1,)])
def test_wait_does_not_take_a_refused_file_for_a_missing_instance(tmp_path, refuse_open, numbers):
    results.open_board(tmp_path, "app")
    publish(tmp_path, 1, "running")
    refuse_open["1.json"] = 2
    states, finished = results.wait(tmp_path, "app", numbers, timeout=0)
    assert not finished and states[1].state == "running" and refuse_open["1.json"] == 0


@pytest.mark.parametrize("numbers", [(), (1,)])
def test_wait_in_the_middle_of_a_replacement(tmp_path, numbers):
    """No Windows a troca não é atômica para quem lê: por um instante, só o `.tmp` está na pasta."""
    results.open_board(tmp_path, "app")
    publish(tmp_path, 1, "running")
    final = results_dir(tmp_path) / "app" / "1.json"
    tmp = final.rename(final.with_name("1.json.0.tmp"))
    threading.Timer(0.1, tmp.replace, (final,)).start()  # o app termina a troca
    states, finished = results.wait(tmp_path, "app", numbers, timeout=0)
    assert not finished and states[1].state == "running"


def test_result_and_cost_survive_a_refused_file(tmp_path, refuse_open, monkeypatch):
    monkeypatch.setenv("FNK_SWARM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv(spawn.OWNER_ENV, "app")
    results.open_board(tmp_path, "app")
    publish(tmp_path, 1, "ok", "fim")
    results.publish_others(tmp_path, "app", [results.Spent("shared context", {}, 1.0)])
    refuse_open.update({"1.json": 1, "others.json": 1})
    assert cli("result", "1") == (0, "## 1 · n1 (claude): done\nfim\n")
    assert [r.name for r in results.read_costs(tmp_path, "app")] == ["shared context"]
    # Preso de vez não é a troca: o comando diz isso, e não que a instância não existe.
    monkeypatch.setattr(results, "READ_SECONDS", 0.05)
    refuse_open["1.json"] = float("inf")
    code, text = cli("result", "1")
    assert code == 2 and "Permission denied" in text and "no instance" not in text


def test_the_last_state_is_not_lost_to_a_reader(tmp_path, held):
    results.open_board(tmp_path, "app")
    publish(tmp_path, 1, "running")
    publish(tmp_path, 2, "running")
    folder = results_dir(tmp_path) / "app"
    with held(folder / "1.json"), held(folder / "2.json"):
        publish(tmp_path, 1, "error")
        publish(tmp_path, 1, "ok", "fim")  # vale o mais novo
        results.withdraw(tmp_path, "app", 2)
    states, finished = results.wait(tmp_path, "app", [1, 2], timeout=10, poll=0.01)
    assert finished and (states[1].state, states[1].text, states[2]) == ("ok", "fim", None)


async def test_no_outdated_tmp_is_left_behind(tmp_path, held):
    """Um `.tmp` que sobrasse pareceria uma troca em curso, mesmo com a instância já apagada."""
    results.open_board(tmp_path, "app")
    publish(tmp_path, 1, "running")
    folder = results_dir(tmp_path) / "app"
    with held(folder / "1.json"):
        publish(tmp_path, 1, "error")
        [outdated] = folder.glob("*.tmp")
        with held(outdated):
            publish(tmp_path, 1, "ok")
            assert outdated.exists()
    await until(lambda: [p.name for p in folder.iterdir()] == ["1.json"])
    assert results.read(tmp_path, "app", 1).state == "ok"


def test_publishing_does_not_block_the_screen(tmp_path, held, monkeypatch):
    """`publish` roda no laço do app: esperar o leitor ali travaria a tela."""
    results.open_board(tmp_path, "app")
    publish(tmp_path, 1, "running")
    caller, sleep = threading.current_thread(), time.sleep

    def sleeping(seconds: float) -> None:
        assert threading.current_thread() is not caller, "publish esperou o leitor"
        sleep(seconds)

    with held(results_dir(tmp_path) / "app" / "1.json"), monkeypatch.context() as patch:
        patch.setattr(time, "sleep", sleeping)
        publish(tmp_path, 1, "ok")


def test_reply_waits_for_the_state_published_before_it(tmp_path, held):
    """Se a resposta do `send` saísse antes, o `wait` seguinte veria o fim da vez anterior."""
    results.open_board(tmp_path, "app")
    publish(tmp_path, 1, "ok", "vez anterior")
    with held(results_dir(tmp_path) / "app" / "1.json"):
        publish(tmp_path, 1, "running")
        results.reply(tmp_path, "app", "a", "sent")
        publish(tmp_path, 1, "running", "mais novo")
        assert results.wait_reply(tmp_path, "app", "a", timeout=0.2) is None
    assert results.wait_reply(tmp_path, "app", "a", timeout=10) == (True, "sent")
    assert results.read(tmp_path, "app", 1).text == "mais novo"


def test_wait_in_the_middle_of_the_closing_says_the_app_closed(tmp_path, monkeypatch):
    """Os arquivos somem antes da pasta: nesse meio, a instância não pode parecer inexistente."""
    results.open_board(tmp_path, "app")
    publish(tmp_path, 1, "running")
    folder, rmdir, seen = results_dir(tmp_path) / "app", os.rmdir, []

    def last_step(path, **kwargs) -> None:
        seen.append([p.name for p in folder.iterdir()])
        for numbers in ((), (1,)):
            with pytest.raises(ValueError, match="closed"):
                results.wait(tmp_path, "app", numbers, timeout=0)
        rmdir(path, **kwargs)

    monkeypatch.setattr(os, "rmdir", last_step)
    results.close_board(tmp_path, "app")
    assert seen == [[]] and not list(results_dir(tmp_path).iterdir())


def test_closing_counts_even_if_a_reader_keeps_the_folder(tmp_path, held):
    """No Windows a pasta fica se alguém está lendo: ela conta como fechada, e o próximo app a apaga."""
    results.open_board(tmp_path, "app")
    publish(tmp_path, 1, "running")
    folder = results_dir(tmp_path) / "app"
    with held(folder / "1.json"):
        publish(tmp_path, 1, "ok")  # recusado: não pode voltar depois
        results.close_board(tmp_path, "app")
        assert folder.is_dir() and not results.is_open(tmp_path, "app")
        with pytest.raises(ValueError, match="closed"):
            results.wait(tmp_path, "app", timeout=0)
    results.open_board(tmp_path, "new")
    assert [p.name for p in results_dir(tmp_path).iterdir()] == ["new"]


async def test_new_tells_the_number_and_wait_prints_the_result(board_app):
    """O caminho do Orquestrador: `new` responde com o número e `wait` espera por ele."""
    app = board_app()
    async with app.run_test(size=WIDE):
        # Numa thread, como um processo à parte; o app consome a fila enquanto isso.
        code, text = await asyncio.to_thread(cli, "new", "--name", "api", "--prompt", "oi")
        assert (code, text) == (0, "created instance 1 · api\n")
        assert record_of(app) is not None  # já publicada: o `wait` seguinte não passa direto
        code, text = await asyncio.to_thread(cli, "wait", "1")
        assert (code, text) == (0, "## 1 · api (live): done\nok\n")
        await app.panel_for(app.instances[0]).send("slow")
        await until(lambda: record_of(app).state == "running")
        code, text = await asyncio.to_thread(cli, "wait", "--timeout", "0.2")
        assert code == 3 and "still running" in text
        assert (await asyncio.to_thread(cli, "wait", "7"))[0] == 2
        app.panel_for(app.instances[0]).cancel_run()
        await until(lambda: record_of(app).state == "stopped")


# ---------- send ----------


async def test_send_reuses_the_instance_and_queues_when_busy(board_app):
    app = board_app()
    async with app.run_test(size=WIDE):
        await asyncio.to_thread(cli, "new", "--name", "api", "--prompt", "oi")
        await asyncio.to_thread(cli, "wait")
        session = app.instances[0]
        code, text = await asyncio.to_thread(cli, "send", "1", "--prompt", "recall")
        assert (code, text) == (0, "sent to instance 1 · api\n")
        assert (await asyncio.to_thread(cli, "wait", "1"))[0] == 0  # espera a 2ª vez, não a 1ª
        assert session.runs == 2 and "oi" in app.panel_for(session).last_reply()  # mesma conversa
        await app.panel_for(session).send("tools")
        await until(lambda: session.is_busy)
        code, text = await asyncio.to_thread(cli, "send", "1", "--prompt", "depois")
        assert code == 0 and "queued for instance 1" in text
        app.update_config(app.config.with_changes(language="pt"))  # salvar as Settings não descarta a fila
        for step in (1, 2, 3):
            (Path(os.environ["FAKE_STORE"]) / f"go-{step}").touch()
        await until(lambda: session.runs == 4 and record_of(app).state == "ok")
        assert "live: depois" in app.panel_for(session).last_reply()
        code, text = await asyncio.to_thread(cli, "send", "8", "--prompt", "x")
        assert code == 2 and "there is no instance 8" in text
        code, text = await asyncio.to_thread(cli, "new", "--name", "web")
        assert "created instance 2 · web\nIdle instances" in text and "1 · api" in text


def test_send_validates_and_needs_an_owner(tmp_path):
    for raw in ({"type": "send", "number": 1}, {"type": "send", "number": True, "prompt": "x"},
                {"type": "send", "number": 0, "prompt": "x"}, {"type": "send", "number": 1, "prompt": " "}):
        with pytest.raises(ValueError):
            spawn.parse(raw)
    with pytest.raises(ValueError):
        spawn.enqueue_send(tmp_path, 1, "x", owner=None)
    spawn.enqueue_send(tmp_path, 2, "x", owner="app")
    assert spawn.drain(tmp_path, owner="other") == []
    assert spawn.drain(tmp_path, owner="app") == [spawn.SendRequest(2, "x")]


# ---------- merge ----------


async def test_result_tells_where_the_work_is_and_merge_brings_it(board_app, repo):  # noqa: F811
    app = board_app("fake")
    app.cwd = repo
    async with app.run_test(size=WIDE):
        await asyncio.to_thread(cli, "new", "--name", "api", "--prompt", "oi")
        code, text = await asyncio.to_thread(cli, "wait", "1")
        tree = app.instances[0].worktree
        assert code == 0 and f"folder: {tree.path} (branch fnk/api)\nchanges not merged yet: none\n" in text
        (tree.path / "novo.txt").write_text("x", encoding="utf-8")
        code, text = await asyncio.to_thread(cli, "result", "1")
        assert "changes not merged yet: A novo.txt\n" in text
        code, text = await asyncio.to_thread(cli, "merge", "1")
        assert code == 0 and "without committing:\nA novo.txt\n" in text
        assert (repo / "novo.txt").read_text(encoding="utf-8") == "x"
        assert "no new changes" in (await asyncio.to_thread(cli, "merge", "1"))[1]
        (tree.path / "novo.txt").write_text("y", encoding="utf-8")
        (repo / "novo.txt").write_text("z", encoding="utf-8")
        code, text = await asyncio.to_thread(cli, "merge", "1")
        assert code == 2 and "conflict" in text and "Nothing was changed" in text
        await app.panel_for(app.instances[0]).send("slow")
        await until(lambda: record_of(app).state == "running")
        code, text = await asyncio.to_thread(cli, "merge", "1")
        assert code == 2 and "has not finished" in text
        await asyncio.to_thread(cli, "new", "--main", "--name", "aqui")
        await until(lambda: record_of(app, 2).state == "idle")  # a pasta é definida em segundo plano
        code, text = await asyncio.to_thread(cli, "merge", "2")
        assert code == 2 and "nothing to merge" in text
        assert (await asyncio.to_thread(cli, "merge", "9"))[0] == 2


async def test_merge_brings_several_and_one_failure_does_not_stop_the_others(board_app, repo):  # noqa: F811
    app = board_app("fake")
    app.cwd = repo
    async with app.run_test(size=WIDE):
        for name in ("a", "b", "c"):
            await asyncio.to_thread(cli, "new", "--name", name, "--prompt", "oi")
        await asyncio.to_thread(cli, "wait")
        for session in app.instances:
            name = "igual.txt" if session.title in "ab" else "c.txt"
            (session.worktree.path / name).write_text(session.title, encoding="utf-8")
        code, text = await asyncio.to_thread(cli, "merge", "1", "2", "3", "1")
        assert code == 2 and "merged instance 1 · a" in text and "merged instance 3 · c" in text
        assert text.count("conflict") == 1 and text.count("merged instance 1") == 1
        assert (repo / "igual.txt").read_text(encoding="utf-8") == "a" and (repo / "c.txt").exists()


def test_long_list_of_changes_is_cut():
    tree = {"path": "/w", "branch": "fnk/n", "base": "b", "repo": "/r"}
    text = results.render(Record(1, "n", "claude", "ok", text="fim", tree=tree),
                          changes=[f"M f{i}" for i in range(results.MAX_CHANGES + 5)])
    assert "(+5 more)\nfim" in text
