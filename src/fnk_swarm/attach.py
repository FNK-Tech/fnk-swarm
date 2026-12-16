"""Cliente do processo de fundo: repassa o teclado e mostra a tela (só Linux, WSL e macOS).

Não sabe nada do app: põe o terminal em modo cru, copia bytes nos dois sentidos e, ao sair por
qualquer motivo (inclusive o processo de fundo morrer), devolve o terminal como estava.
"""

from __future__ import annotations

import json
import os
import selectors
import shutil
import signal
import socket
import sys
import termios
import tty
from contextlib import suppress

from fnk_swarm.core import background as bg

# Desfaz `background_host.START_SEQUENCES` e o teclado do kitty.
RESET = (
    "\x1b[?2004l\x1b[?7h\x1b[?1000l\x1b[?1003l\x1b[?1015l\x1b[?1006l\x1b[?1004l"
    "\x1b[<u\x1b[?1049l\x1b[?25h\x1b[0m"
)


def _size() -> bytes:
    cols, rows = shutil.get_terminal_size()
    return json.dumps({"cols": cols, "rows": rows, "protocol": bg.PROTOCOL}).encode("utf-8")


def _write(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def _on_sigterm(signum: int, frame: object) -> None:
    raise SystemExit(128 + signum)


def attach(sock: socket.socket) -> str:
    """Mostra o app até desconectar. Devolve o texto de despedida ("" se a conexão caiu)."""
    stdin, stdout = sys.stdin.fileno(), sys.stdout.fileno()
    saved = termios.tcgetattr(stdin)
    wake_read, wake_write = os.pipe()
    os.set_blocking(wake_write, False)
    previous_wakeup = signal.set_wakeup_fd(wake_write, warn_on_full_buffer=False)
    handlers = {
        signal.SIGWINCH: signal.signal(signal.SIGWINCH, lambda *_: None),  # acorda o select abaixo
        signal.SIGTERM: signal.signal(signal.SIGTERM, _on_sigterm),
    }
    try:
        tty.setraw(stdin, termios.TCSANOW)
        sock.sendall(bg.frame(bg.HELLO, _size()))
        return _relay(sock, stdin, stdout, wake_read)
    finally:
        signal.set_wakeup_fd(previous_wakeup)
        for number, handler in handlers.items():
            signal.signal(number, handler)
        os.close(wake_read)
        os.close(wake_write)
        sock.close()
        with suppress(OSError, termios.error):  # a janela pode já ter fechado
            _write(stdout, RESET.encode("ascii"))
            # TCSAFLUSH: joga fora cliques e teclas que chegaram tarde demais para o app.
            termios.tcsetattr(stdin, termios.TCSAFLUSH, saved)


def _relay(sock: socket.socket, stdin: int, stdout: int, wake: int) -> str:
    buffer = bytearray()
    with selectors.DefaultSelector() as selector:
        for source in (sock, stdin, wake):
            selector.register(source, selectors.EVENT_READ)
        while True:
            for key, _ in selector.select():
                if key.fileobj == wake:
                    os.read(wake, 1024)
                    _send(sock, bg.RESIZE, _size())
                elif key.fileobj == stdin:
                    try:
                        data = os.read(stdin, 65536)
                    except OSError:  # a janela do terminal fechou
                        data = b""
                    if not data:
                        return ""
                    _send(sock, bg.INPUT, data)
                else:
                    try:
                        data = sock.recv(262144)
                    except OSError:
                        data = b""
                    if not data:
                        return ""
                    buffer += data
                    while len(buffer) >= bg.HEADER.size:
                        kind, length = bg.HEADER.unpack_from(buffer)
                        end = bg.HEADER.size + length
                        if len(buffer) < end:
                            break
                        payload = bytes(buffer[bg.HEADER.size:end])
                        del buffer[:end]
                        if kind == bg.OUTPUT:
                            _write(stdout, payload)
                        elif kind == bg.BYE:
                            return payload.decode("utf-8", "replace")


def _send(sock: socket.socket, kind: bytes, payload: bytes) -> None:
    with suppress(OSError):  # conexão caída: o `recv` seguinte devolve vazio e encerra
        sock.sendall(bg.frame(kind, payload))
