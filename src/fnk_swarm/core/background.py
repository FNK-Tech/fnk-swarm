"""Processo de fundo por pasta: onde ele fica, como é achado e como se fala com ele.

`fnk-swarm` não roda o app no próprio terminal: sobe um processo separado (`background_host.py`),
com sessão própria, que é o dono do app e dos agentes, e só mostra a tela dele (`attach.py`).
Fechar o terminal desconecta; o processo segue.

Em `<user_data_dir>/run/` (0700), por pasta: `<chave>.lock` (travado enquanto o processo vive: é a
fonte da verdade), `<chave>.sock` (socket Unix) e `<chave>.json` (id do app, para `new`/`delete`).

Só Linux (WSL incluído) e macOS. No Windows `SUPPORTED` é falso e o app roda no próprio terminal.

Todo comando `fnk-swarm` importa este módulo: o que só serve para falar com o processo é importado na hora.
"""

from __future__ import annotations

import json
import os
import struct
import sys
import time
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fnk_swarm.core.paths import ensure_data_dir, log_dir

if TYPE_CHECKING:
    import socket

SUPPORTED = sys.platform != "win32"
# Muda quando um cliente novo não consegue mais falar com um processo antigo (exceto STOP).
PROTOCOL = 1
START_TIMEOUT = 20.0
# `sun_path` tem 104 bytes no macOS e 108 no Linux, com o zero final.
MAX_SOCKET_PATH = 100

# Cada mensagem: 1 byte de tipo + tamanho (uint32) + conteúdo.
HEADER = struct.Struct("!cI")
MAX_FRAME = 64 * 1024 * 1024
# cliente -> processo
HELLO, INPUT, RESIZE, STOP = b"H", b"I", b"S", b"Q"
# processo -> cliente
OUTPUT, BYE = b"O", b"X"


class BackgroundError(Exception):
    """Falha ao subir ou achar o processo de fundo; a mensagem é segura para exibir."""


@dataclass(frozen=True)
class Endpoint:
    """Arquivos do processo de fundo de uma pasta."""

    cwd: Path
    lock: Path
    socket: Path
    info: Path
    log: Path


def endpoint(data_dir: Path, cwd: Path) -> Endpoint:
    import hashlib

    cwd = cwd.resolve()
    key = hashlib.sha256(os.fsencode(cwd)).hexdigest()[:16]
    run = data_dir / "run"
    sock = run / f"{key}.sock"
    if len(os.fsencode(sock)) > MAX_SOCKET_PATH:
        # Pasta de dados funda demais para um socket: vai para uma pasta temporária só do usuário.
        unique = hashlib.sha256(os.fsencode(data_dir.resolve())).hexdigest()[:8]
        sock = _private_temp_dir() / f"{unique}-{key}.sock"
    return Endpoint(cwd, run / f"{key}.lock", sock, run / f"{key}.json",
                    log_dir(data_dir) / f"background-{key}.log")


def _private_temp_dir() -> Path:
    """Pasta 0700 nossa em /tmp; recusa uma criada por outro usuário (ou um link)."""
    import stat
    import tempfile

    uid = os.getuid()
    base = Path(tempfile.gettempdir())
    path = (base if len(os.fsencode(base)) < 60 else Path("/tmp")) / f"fnk-swarm-{uid}"
    with suppress(FileExistsError):
        path.mkdir(mode=0o700)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != uid or info.st_mode & 0o077:
        raise BackgroundError(f"unsafe folder for the background socket: {path}")
    return path


def frame(kind: bytes, payload: bytes = b"") -> bytes:
    return HEADER.pack(kind, len(payload)) + payload


def connect(where: Endpoint) -> socket.socket | None:
    """Conexão com o processo de fundo da pasta; None se não houver um vivo."""
    import socket

    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.connect(str(where.socket))
    except OSError:
        sock.close()
        return None
    return sock


def connect_or_start(where: Endpoint, timeout: float = START_TIMEOUT) -> socket.socket:
    """Conecta; se não houver processo, sobe um e espera ele abrir o socket.

    Dois terminais ao mesmo tempo podem subir dois: o segundo perde a trava e sai sozinho.
    """
    if sock := connect(where):
        return sock
    import subprocess

    ensure_data_dir(where.lock.parent)
    ensure_data_dir(where.log.parent)
    # `-P`: um `json.py` na pasta do projeto não pode entrar no lugar do módulo de verdade.
    argv = [sys.executable, "-P", "-m", "fnk_swarm.background_host"]
    env = {k: v for k, v in os.environ.items() if k not in {"COLUMNS", "LINES"}}
    with open(os.open(where.log, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as log:
        # Sessão nova: o SIGHUP do terminal que fecha não chega ao processo nem aos agentes.
        proc = subprocess.Popen(argv, cwd=where.cwd, env=env, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=log, start_new_session=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if sock := connect(where):
            return sock
        if proc.poll() not in (None, 0):
            break
        time.sleep(0.03)
    if proc.poll() is None:
        proc.terminate()
    raise BackgroundError(f"the background process did not start. Details: {where.log}")


def owner_of(data_dir: Path, cwd: Path) -> str | None:
    """Id do app que roda em segundo plano nesta pasta, para `fnk-swarm new`/`delete`."""
    if not SUPPORTED:
        return None
    try:
        where = endpoint(data_dir, cwd)
        sock = connect(where)
        if sock is None:
            return None
        sock.close()
        owner = json.loads(where.info.read_text(encoding="utf-8"))["app_id"]
    except (OSError, ValueError, KeyError, TypeError, BackgroundError):
        return None
    return owner if isinstance(owner, str) else None


def known(data_dir: Path) -> list[Endpoint]:
    """Pastas com processo de fundo registrado; um que foi morto à força também deixa o registro."""
    found = []
    for info in sorted((data_dir / "run").glob("*.json")):
        with suppress(OSError, ValueError, KeyError, TypeError):  # saiu agora, ou arquivo estragado
            found.append(endpoint(data_dir, Path(json.loads(info.read_text(encoding="utf-8"))["cwd"])))
    return found


def stop(where: Endpoint, timeout: float = 30.0) -> bool:
    """Encerra o processo da pasta e os agentes dele. False se não havia nenhum."""
    sock = connect(where)
    if sock is None:
        return False
    with sock:
        sock.settimeout(timeout)
        try:
            sock.sendall(frame(STOP))
            while sock.recv(65536):  # o socket só fecha com tudo encerrado
                pass
        except TimeoutError as exc:
            raise BackgroundError("the background process is taking too long to stop") from exc
        except OSError:
            pass
    return True
