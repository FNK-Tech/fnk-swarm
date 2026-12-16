"""Processo de fundo: roda o `FnkSwarmApp` sem terminal e o mostra a quem se conectar.

`python -m fnk_swarm.background_host`, na pasta do projeto, iniciado por `core/background.py`.
O app é o mesmo de sempre; só o driver do Textual muda: em vez de ler e escrever no terminal, usa o
socket. Sem ninguém conectado, o que seria desenhado é descartado, e a tela inteira é redesenhada
quando alguém volta. Um terminal por vez: o mais novo assume.

Só POSIX (ver `core/background.py`).
"""

from __future__ import annotations

import asyncio
import fcntl
import io
import json
import os
import signal
import socket
import sys
import traceback
from codecs import getincrementaldecoder
from contextlib import suppress
from pathlib import Path

from textual import constants, events
from textual._xterm_parser import XTermParser
from textual.driver import Driver
from textual.geometry import Size

from fnk_swarm.app import FnkSwarmApp
from fnk_swarm.core import background as bg
from fnk_swarm.core.config import load_settings
from fnk_swarm.core.i18n import t

FIRST_CLIENT_TIMEOUT = 30.0
# Cliente que não lê (terminal travado): melhor desconectá-lo do que guardar a saída sem fim.
MAX_PENDING_OUTPUT = 32 * 1024 * 1024

# As mesmas sequências do `LinuxDriver` do Textual; quem as desfaz é o cliente (`attach.RESET`).
START_SEQUENCES = (
    "\x1b[?1049h\x1b[2J"  # tela alternativa, limpa
    "\x1b[?1000h\x1b[?1003h\x1b[?1015h\x1b[?1006h"  # mouse
    "\x1b[?25l\x1b[?1004h\x1b[?2004h\x1b[?7l"  # sem cursor; avisos de foco; colar; sem quebra de linha
)
KITTY_KEYS = "\x1b[>25u"  # 1 (desambigua Esc) + 8 (todas as teclas) + 16 (texto associado)
QUERY_SYNC = "\x1b[?2026$p"


class Client:
    """Um terminal conectado."""

    def __init__(self, writer: asyncio.StreamWriter) -> None:
        self.writer = writer
        self.parser = XTermParser()
        self.decode = getincrementaldecoder("utf-8")(errors="replace").decode

    def send(self, kind: bytes, payload: bytes = b"") -> None:
        if self.writer.is_closing():
            return
        if self.writer.transport.get_write_buffer_size() > MAX_PENDING_OUTPUT:
            self.writer.transport.abort()
            return
        self.writer.write(bg.frame(kind, payload))


class SocketDriver(Driver):
    """Driver do Textual que fala com o cliente da vez, se houver um."""

    _app: FnkSwarmApp

    def write(self, data: str) -> None:
        if self._app.host is not None:
            self._app.host.write(data)

    def start_application_mode(self) -> None:
        if self._app.host is not None:
            self._app.host.ready(self)

    def disable_input(self) -> None:
        pass

    def stop_application_mode(self) -> None:
        pass


class Host:
    """Liga o socket ao app. `app.host` é este objeto."""

    def __init__(self, app: FnkSwarmApp, where: bg.Endpoint) -> None:
        self.app = app
        self.where = where
        self.client: Client | None = None
        self.driver: SocketDriver | None = None
        self.size = (80, 24)
        self._first = asyncio.Event()
        self._stopping = False
        self._writers: set[asyncio.StreamWriter] = set()
        app.host = self
        app.driver_class = SocketDriver

    @property
    def attached(self) -> bool:
        return self.client is not None

    # ---------- vida do processo ----------

    async def run(self, sock: socket.socket) -> int:
        loop = asyncio.get_running_loop()
        loop.add_signal_handler(signal.SIGTERM, self.stop)
        server = await asyncio.start_unix_server(self._serve, sock=sock)
        # O traceback do Textual mostra variáveis locais, que podem ter chaves do ambiente: nada dele
        # vai para o log. O nosso, abaixo, traz só as linhas de código e a mensagem do erro.
        self.app.error_console.file = io.StringIO()
        try:
            async with asyncio.timeout(FIRST_CLIENT_TIMEOUT):
                await self._first.wait()
            if not self._stopping:
                await self.app.run_async(size=self.size)
        except TimeoutError:
            return 0
        finally:
            server.close()
            self._stopping = True
            error = getattr(self.app, "_exception", None)
            if error is not None:
                traceback.print_exception(error, file=sys.stderr)
            key = "background.crashed" if error is not None else "background.stopped"
            self._dismiss(t(key, self.app.language, path=self.where.log))
            for writer in list(self._writers):
                with suppress(OSError):
                    writer.close()
                    await asyncio.wait_for(writer.wait_closed(), 2)
        return 1 if error is not None else 0

    def stop(self) -> None:
        """Encerra tudo: os agentes param quando os painéis são desmontados."""
        self._stopping = True
        self._first.set()
        if self.driver is not None:
            self.app.exit()

    # ---------- terminal conectado ----------

    def write(self, data: str) -> None:
        if self.client is not None:
            self.client.send(bg.OUTPUT, data.encode("utf-8", "replace"))

    def ready(self, driver: SocketDriver) -> None:
        """O app começou: quem esperava já pode ver a tela."""
        self.driver = driver
        if self._stopping:
            self.app.call_later(self.app.exit)
        elif self.client is not None:
            self._show()

    def _show(self) -> None:
        assert self.driver is not None
        self.write(START_SEQUENCES)
        if not constants.DISABLE_KITTY_KEY:
            self.write(KITTY_KEYS)
        if os.environ.get("TERM_PROGRAM") != "Apple_Terminal":
            self.write(QUERY_SYNC)
        self._resize()
        self.driver.send_message(events.AppFocus())

    def _resize(self) -> None:
        if self.driver is not None:
            size = Size(*self.size)
            self.driver.send_message(events.Resize(size, size))

    def detach(self) -> None:
        """`q`/`Ctrl+C`: solta o terminal; o app segue, a não ser que não haja nada a manter."""
        if not self.app.worth_keeping:
            self.app.exit()
            return
        self._dismiss(t("background.detached", self.app.language, count=len(self.app.instances)))

    def _dismiss(self, message: str) -> None:
        client, self.client = self.client, None
        if client is None:
            return
        client.send(bg.BYE, message.encode("utf-8"))
        with suppress(OSError):
            client.writer.close()
        self._on_detached()

    def _on_detached(self) -> None:
        if self.driver is not None and not self._stopping:
            # Como perder o foco da janela: para o cursor piscando, e o foco volta com AppFocus.
            self.driver.send_message(events.AppBlur())

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        client = Client(writer)
        self._writers.add(writer)
        try:
            while True:
                kind, length = bg.HEADER.unpack(await reader.readexactly(bg.HEADER.size))
                if length > bg.MAX_FRAME:
                    break
                payload = await reader.readexactly(length)
                if kind == bg.STOP:
                    self.stop()
                    await reader.read()  # fica aberto até o fim: é como quem pediu sabe que acabou
                    break
                if kind == bg.HELLO:
                    self._attach(client, json.loads(payload))
                elif client is not self.client:
                    continue
                elif kind == bg.RESIZE:
                    self.size = _size(json.loads(payload))
                    self._resize()
                elif kind == bg.INPUT:
                    self._input(client, payload)
        except (OSError, EOFError, ValueError, KeyError, TypeError):
            pass  # o terminal fechou, ou mandou algo que não é do protocolo
        finally:
            self._writers.discard(writer)
            writer.close()
            if client is self.client:  # janela fechada, sem `q`
                self.client = None
                if self.app.worth_keeping or self.driver is None:
                    self._on_detached()
                else:
                    self.app.exit()

    def _attach(self, client: Client, hello: dict) -> None:
        size = _size(hello)
        if hello.get("protocol") != bg.PROTOCOL:
            client.send(bg.BYE, b"fnk-swarm: this folder is running another version of FNK Swarm. "
                                b"Run `fnk-swarm stop` here (it ends its agents) and open it again.")
            client.writer.close()
            return
        if self.client is not None:
            previous, self.client = self.client, None
            previous.send(bg.BYE, t("background.taken", self.app.language).encode("utf-8"))
            previous.writer.close()
        self.client, self.size = client, size
        self._first.set()
        if self.driver is not None:
            self._show()
            self.app.call_later(self.app.on_reattach)

    def _input(self, client: Client, data: bytes) -> None:
        if self.driver is None:
            return
        self._tick(client)  # um Esc já vencido não se junta a esta tecla (viraria Alt+tecla)
        for message in client.parser.feed(client.decode(data)):
            self.driver.process_message(message)
        # Um Esc sozinho só se distingue do começo de uma sequência pelo tempo.
        asyncio.get_running_loop().call_later(constants.ESCAPE_DELAY + 0.02, self._tick, client)

    def _tick(self, client: Client) -> None:
        if client is self.client and self.driver is not None:
            for message in client.parser.tick():
                self.driver.process_message(message)


def _size(raw: dict) -> tuple[int, int]:
    return max(1, int(raw["cols"])), max(1, int(raw["rows"]))


def main() -> int:
    cwd = Path.cwd()
    settings = load_settings(cwd)
    assert settings.data_dir is not None
    where = bg.endpoint(settings.data_dir, cwd)
    lock = open(where.lock, "a", encoding="utf-8")  # aberto (e travado) até o processo morrer
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0  # outro terminal subiu o processo desta pasta no mesmo instante
    where.socket.unlink(missing_ok=True)  # com a trava na mão, é resto de um processo morto

    async def serve() -> int:
        app = FnkSwarmApp(settings=settings, persist=True, poll_spawn=True, cwd=cwd, check_updates=True)
        host = Host(app, where)
        tmp = where.info.with_suffix(".tmp")
        tmp.write_text(json.dumps({"app_id": app.app_id, "pid": os.getpid(), "cwd": str(cwd)}),
                       encoding="utf-8")
        tmp.replace(where.info)
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(where.socket))
        return await host.run(sock)

    try:
        return asyncio.run(serve())
    finally:
        where.socket.unlink(missing_ok=True)
        where.info.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
