"""Fechar e reabrir o fnk-swarm de verdade: processo de fundo, cliente num PTY e um `claude` falso."""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import time
from codecs import getincrementaldecoder
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from fnk_swarm.core import background as bg
from fnk_swarm.core import spawn

from .conftest import LIVE_SCRIPT, make_app

pytestmark = pytest.mark.skipif(not bg.SUPPORTED, reason="processo de fundo só em Linux e macOS")
TIMEOUT = 25.0
_ESCAPES = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*\x07|.)")


def wait(condition, what="condição", timeout=TIMEOUT):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if result := condition():
            return result
        time.sleep(0.03)
    raise AssertionError(f"não aconteceu a tempo: {what}")


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class Terminal:
    """`fnk-swarm` rodando num PTY de 130x40."""

    def __init__(self, swarm: Swarm) -> None:
        import fcntl
        import struct
        import termios

        self.master, slave = os.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 130, 0, 0))
        self.before = termios.tcgetattr(slave)
        self.proc = subprocess.Popen([sys.executable, "-P", "-m", "fnk_swarm"], cwd=swarm.cwd, env=swarm.env,
                                     stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
        self.slave = slave
        os.set_blocking(self.master, False)
        self.raw = ""
        self.decode = getincrementaldecoder("utf-8")("replace").decode  # um caractere pode vir em duas leituras

    def read(self) -> str:
        try:
            while data := os.read(self.master, 65536):
                self.raw += self.decode(data)
        except OSError:
            pass
        return _ESCAPES.sub("", self.raw)

    def expect(self, text: str) -> str:
        try:
            return wait(lambda: self.read() if text in self.read() else "", text)
        except AssertionError:
            raise AssertionError(f"{text!r} não apareceu em:\n{self.read()[-6000:]}") from None

    def keys(self, data: str) -> None:
        for char in data:  # como alguém digitando: colado num bloco só, cada tecla ainda é uma
            os.write(self.master, char.encode("utf-8"))
            time.sleep(0.01)

    def type_task(self, text: str) -> None:
        """Entra no INSERT e envia; espera o foco inicial assentar (uma letra cedo demais seria atalho)."""
        time.sleep(0.5)
        self.keys("i")
        time.sleep(0.3)
        self.expect("INSERT")
        self.keys(text + "\r")

    def wait_exit(self) -> int:
        wait(lambda: self.read() is not None and self.proc.poll() is not None, "cliente sair")
        self.read()
        return self.proc.returncode


class Swarm:
    def __init__(self, tmp_path: Path) -> None:
        self.cwd = tmp_path / "proj"
        self.data = tmp_path / "data"
        self.store = tmp_path / "store"
        bin_dir, config = tmp_path / "bin", tmp_path / "config"
        for folder in (self.cwd, self.store, bin_dir, config):
            folder.mkdir()
        # um módulo da pasta do projeto não pode entrar no lugar de um nosso no processo de fundo
        (self.cwd / "platformdirs.py").write_text("raise SystemExit('sequestrado')", encoding="utf-8")
        claude = bin_dir / "claude"
        claude.write_text(f"#!{sys.executable}\nimport sys; sys.argv.pop(1)\n{LIVE_SCRIPT}", encoding="utf-8")
        claude.chmod(0o755)
        (config / "config.json").write_text(
            json.dumps({"default_agent": "claude", "check_updates": False}), encoding="utf-8")
        self.env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "TERM": "xterm-256color",
                    "FNK_SWARM_DATA_DIR": str(self.data), "FNK_SWARM_CONFIG_DIR": str(config),
                    "FAKE_STORE": str(self.store), "PYTHONPATH": str(Path(bg.__file__).parents[2])}
        self.env.pop(spawn.OWNER_ENV, None)
        self.where = bg.endpoint(self.data, self.cwd)
        self.terminals: list[Terminal] = []

    def open(self) -> Terminal:
        terminal = Terminal(self)
        self.terminals.append(terminal)
        return terminal

    def cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        """Roda o comando lendo os terminais abertos, como uma janela de verdade.

        Sem leitura o PTY enche (no macOS, com poucos KB) e prende o cliente: num `stop`, a despedida não chega
        a tempo e ele sai com 1, "connection lost".
        """
        with ThreadPoolExecutor(1) as pool:
            command = pool.submit(subprocess.run, [sys.executable, "-P", "-m", "fnk_swarm", *args], cwd=self.cwd,
                                  env=self.env, capture_output=True, text=True, encoding="utf-8", timeout=60)
            while not command.done():
                for terminal in self.terminals:
                    terminal.read()
                time.sleep(0.02)
        return command.result()

    @property
    def pid(self) -> int:
        return json.loads(self.where.info.read_text(encoding="utf-8"))["pid"]

    def go(self, n: int) -> None:
        (self.store / f"go-{n}").touch()


@pytest.fixture
def swarm(tmp_path):
    swarm = Swarm(tmp_path)
    yield swarm
    bg.stop(swarm.where)
    for terminal in swarm.terminals:
        if terminal.proc.poll() is None:
            terminal.proc.kill()
        terminal.proc.wait()
        for fd in (terminal.master, terminal.slave):
            try:
                os.close(fd)
            except OSError:
                pass


def agent_pid(terminal: Terminal) -> int:
    terminal.expect("live: ")
    return int(re.search(r"pid=(\d+)", terminal.read())[1])


def test_work_goes_on_while_closed_and_reopening_shows_it(swarm):
    first = swarm.open()
    first.expect("Orchestrator is ready")
    first.keys("n")
    first.expect("NEW INSTANCE")
    first.keys("\r")
    first.expect("Task for instance 1")
    first.expect("INSERT")
    time.sleep(0.5)
    first.keys("tools please\r")
    first.expect("before")
    agent, host = agent_pid(first), swarm.pid
    first.keys("\x03")  # Ctrl+C dentro do campo de texto
    assert first.wait_exit() == 0
    assert "keeps running in the background (1 instance(s))" in first.read()
    assert first.raw.rindex("\x1b[?1049l") > first.raw.rindex("\x1b[?1049h")  # devolveu o terminal
    import termios

    assert termios.tcgetattr(first.slave)[3] == first.before[3]
    assert alive(agent) and alive(host)

    for n in (1, 2, 3):  # a vez termina sem nenhum terminal aberto
        swarm.go(n)
    time.sleep(1)
    again = swarm.open()
    again.expect("after")
    text = again.expect("instance 1")
    assert "tools please" in text and "before" in text  # o histórico e o que veio depois
    assert swarm.pid == host and alive(agent)

    again.type_task("recall")  # mesma conversa, mesmo processo do agente
    again.expect("recall: ")
    again.read()
    shown = len(again.raw)
    again.keys("\x1b")
    wait(lambda: again.read() and "NORMAL" in _ESCAPES.sub("", again.raw[shown:]), "voltar ao NORMAL")
    again.keys("q")
    assert again.wait_exit() == 0 and alive(agent)

    # só o delete encerra a instância; de um terminal avulso, na mesma pasta
    assert swarm.cli("delete", "1").returncode == 0
    wait(lambda: not alive(agent), "agente encerrado pelo delete")
    assert alive(host)  # o Orquestrador nunca usado não conta, mas ninguém pediu para fechar

    assert swarm.cli("stop").stdout.strip() == "stopped"
    wait(lambda: not alive(host), "processo de fundo encerrado")
    assert not swarm.where.socket.exists()
    assert "nothing is running" in swarm.cli("stop").stdout


def test_orchestrator_survives_a_closed_window(swarm):
    first = swarm.open()
    first.expect("Orchestrator is ready")
    first.type_task("hello there")
    agent = agent_pid(first)
    first.proc.send_signal(signal.SIGKILL)  # a janela sumiu, sem `q`
    first.proc.wait()
    time.sleep(0.5)
    assert alive(agent)
    again = swarm.open()
    again.expect("live: hello there")
    newest = swarm.open()  # outro terminal na mesma pasta assume
    newest.expect("live: hello there")
    assert again.wait_exit() == 0
    assert "opened in another terminal" in again.read()
    assert swarm.cli("stop").returncode == 0
    assert newest.wait_exit() == 0 and not alive(agent)


def test_stop_all_ends_every_folder_from_anywhere(swarm, tmp_path):
    (swarm.data / "run").mkdir(parents=True)
    (swarm.data / "run" / "broken.json").write_text("{", encoding="utf-8")
    home, hosts = swarm.cwd, []
    other, elsewhere = tmp_path / "other", tmp_path / "elsewhere"
    other.mkdir()
    elsewhere.mkdir()
    try:
        for folder in (home, other):
            swarm.cwd = folder
            swarm.open().expect("Orchestrator is ready")
            hosts.append(json.loads(bg.endpoint(swarm.data, folder).info.read_text(encoding="utf-8"))["pid"])
        for folder, name in ((home, "api"), (other, "web")):
            swarm.cwd = folder
            assert swarm.cli("new", "--name", name, "--main").returncode == 0
        swarm.cwd = elsewhere
        listed = swarm.cli("list").stdout
        blocks = dict(re.findall(r"^(/.*)\n((?:  .*\n)*)", listed, re.M))
        assert blocks.keys() == {str(home), str(other)}
        assert "1 · api (claude): no task yet" in blocks[str(home)] and "web" not in blocks[str(home)]
        assert "1 · web (claude): no task yet" in blocks[str(other)]
        assert "--all" in swarm.cli("stop").stdout and all(map(alive, hosts))
        done = swarm.cli("stop", "--all")
        assert done.returncode == 0
        assert set(done.stdout.splitlines()) == {f"stopped: {home}", f"stopped: {other}"}
        for terminal in swarm.terminals:  # lê o PTY: cheio, ele prenderia o cliente, pai do processo
            assert terminal.wait_exit() == 0
        wait(lambda: not any(map(alive, hosts)), "processos de fundo encerrados")
        assert "nothing is running in any folder" in swarm.cli("stop", "--all").stdout
        assert "nothing is running in any folder" in swarm.cli("list").stdout
    finally:
        bg.stop(bg.endpoint(swarm.data, other))


def test_unused_app_leaves_nothing_behind(swarm):
    terminal = swarm.open()
    terminal.expect("Orchestrator is ready")
    host = swarm.pid
    terminal.keys("q")
    assert terminal.wait_exit() == 0
    wait(lambda: not alive(host), "processo de fundo sair")


def test_killed_host_gives_the_terminal_back_and_can_be_reopened(swarm):
    terminal = swarm.open()
    terminal.expect("Orchestrator is ready")
    os.kill(swarm.pid, signal.SIGKILL)
    assert terminal.wait_exit() == 1
    assert "connection lost" in terminal.read()
    assert terminal.raw.rindex("\x1b[?1049l") > terminal.raw.rindex("\x1b[?1049h")
    again = swarm.open()  # nem a trava nem o socket do processo morto impedem
    again.expect("Orchestrator is ready")


def test_resize_reaches_the_app(swarm):
    import fcntl
    import struct
    import termios

    terminal = swarm.open()
    terminal.expect("INSTANCES")  # sidebar, no layout largo
    assert "\u2630" not in terminal.read()
    fcntl.ioctl(terminal.slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 64, 0, 0))
    terminal.proc.send_signal(signal.SIGWINCH)
    terminal.expect("\u2630")  # badge que só existe no layout compacto


async def test_app_error_is_logged_without_local_variables(tmp_path, capsys):
    """O traceback do Textual mostraria as variáveis locais, e nelas as chaves do ambiente."""
    import asyncio
    import socket

    from fnk_swarm.background_host import Host

    def broken() -> None:
        secret = {"KEY": "sk-" + "segredo"}
        raise RuntimeError(f"quebrou com {len(secret)} item")

    where = bg.endpoint(tmp_path, tmp_path)
    where.socket.parent.mkdir(parents=True, exist_ok=True)
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.bind(str(where.socket))
    sock.listen()
    app = make_app()
    running = asyncio.create_task(Host(app, where).run(sock))
    reader, writer = await asyncio.open_unix_connection(str(where.socket))
    writer.write(bg.frame(bg.HELLO, json.dumps({"cols": 80, "rows": 24, "protocol": bg.PROTOCOL}).encode()))
    await reader.read(1)
    app.call_later(broken)
    assert await asyncio.wait_for(running, TIMEOUT) == 1
    rest = await reader.read()
    writer.close()
    assert str(where.log) in rest.decode("utf-8", "replace")
    captured = capsys.readouterr()
    assert "quebrou com 1 item" in captured.err and "sk-segredo" not in captured.err + captured.out


def test_socket_path_never_exceeds_the_limit(tmp_path):
    deep = tmp_path / ("d" * 120)
    where = bg.endpoint(deep, tmp_path)
    assert len(os.fsencode(where.socket)) <= bg.MAX_SOCKET_PATH
    assert where.socket.parent.stat().st_mode & 0o077 == 0
    assert bg.endpoint(deep, tmp_path) == where != bg.endpoint(deep, tmp_path.parent)


def test_unowned_requests_wait_for_an_attached_app(tmp_path):
    spawn.enqueue_new(tmp_path, name="solta")
    assert spawn.drain(tmp_path, owner="a", unowned=False) == []
    assert [r.name for r in spawn.drain(tmp_path, owner="a")] == ["solta"]


async def test_ctrl_w_asks_before_deleting_and_spares_the_orchestrator():
    app = make_app(auto_start_orchestrator=True)
    async with app.run_test() as pilot:
        await pilot.pause()
        await pilot.press("ctrl+w", "enter")
        await pilot.pause()
        assert app.orchestrator is not None and not app.worth_keeping
        await app.add_session()
        await pilot.press("ctrl+w", "escape")
        await pilot.pause()
        assert len(app.instances) == 1 and app.worth_keeping
