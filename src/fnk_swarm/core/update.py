"""Aviso de atualização: compara o commit instalado (direct_url.json do uv) com o do repositório.

Só vale para instalações `uv tool install git+...`. Instalação editável ou de pasta local não
tem commit gravado: nada a avisar. Sem rede, sem git ou repositório inacessível: silêncio.
O `git ls-remote` usa as credenciais do próprio git (SSH/https), então funciona com repo privado.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import tomllib
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from fnk_swarm.core.paths import ensure_data_dir

DIST_NAME = "fnk-swarm"
CHECK_INTERVAL = 24 * 60 * 60  # no máximo uma consulta ao repositório por dia
TIMEOUT = 8.0
CACHE_FILE = "update-check.json"
OLD_MARK = ".fnk-swarm-old-"  # .exe em uso, tirado do caminho durante a atualização (Windows)


@dataclass(frozen=True)
class InstallSource:
    url: str  # sem o prefixo git+
    commit: str
    revision: str | None = None  # @branch/tag pedido na instalação, se houve

    @property
    def requirement(self) -> str:
        return f"git+{self.url}" + (f"@{self.revision}" if self.revision else "")


def install_source(raw: str | None = None) -> InstallSource | None:
    """Origem git da instalação atual (PEP 610), ou None (editável, local, wheel)."""
    if raw is None:
        # Só pastas: no Windows o sys.path tem o próprio fnk-swarm.exe (um zip), que o importlib
        # deixaria aberto, e aberto ele não pode ser renomeado em `executables_aside`.
        folders = [entry for entry in sys.path if Path(entry).is_dir()]
        found = next(iter(metadata.distributions(name=DIST_NAME, path=folders)), None)
        if found is None:
            return None
        raw = found.read_text("direct_url.json")
    try:
        data = json.loads(raw or "")
        vcs = data["vcs_info"]
        if vcs.get("vcs") != "git" or not vcs.get("commit_id"):
            return None
        return InstallSource(data["url"], vcs["commit_id"], vcs.get("requested_revision"))
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def remote_commit(source: InstallSource, timeout: float = TIMEOUT) -> str | None:
    """Commit atual do branch instalado (HEAD se não houve @revisão)."""
    git = shutil.which("git")
    if git is None:
        return None
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}  # nunca pedir senha: falha em silêncio
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")
    try:
        out = subprocess.run(
            [git, "ls-remote", source.url, source.revision or "HEAD"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, env=env, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0 or not out.stdout.strip():
        return None
    return out.stdout.split()[0]


def update_available(data_dir: Path | None, *, source: InstallSource | None = None,
                     now: float | None = None, fetch=remote_commit) -> bool:
    """True se o repositório tem commit diferente do instalado. Consulta guardada por um dia."""
    source = source or install_source()
    if source is None:
        return False
    now = time.time() if now is None else now
    cache = data_dir / CACHE_FILE if data_dir is not None else None
    remote = None
    if cache is not None:
        try:
            saved = json.loads(cache.read_text(encoding="utf-8"))
            if saved.get("url") == source.url and now - float(saved["checked"]) < CHECK_INTERVAL:
                remote = saved.get("remote")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
    if remote is None:
        remote = fetch(source)
        if remote is None:
            return False
        if cache is not None:
            try:
                ensure_data_dir(cache.parent)
                tmp = cache.with_name(CACHE_FILE + ".tmp")
                tmp.write_text(json.dumps({"url": source.url, "checked": now, "remote": remote}),
                               encoding="utf-8")
                tmp.replace(cache)
            except OSError:
                pass
    return remote != source.commit


def update_argv(source: InstallSource) -> list[str] | None:
    """`uv tool install --force git+<origem>` (None se o uv não está no PATH)."""
    uv = shutil.which("uv")
    return [uv, "tool", "install", "--force", source.requirement] if uv else None


def launchers(prefix: Path) -> list[Path]:
    """Os .exe que o uv pôs no PATH (ex.: ~/.local/bin/fnk-swarm.exe), segundo o recibo dele."""
    try:
        receipt = tomllib.loads((prefix / "uv-receipt.toml").read_text(encoding="utf-8"))
        return [Path(entry["install-path"]) for entry in receipt["tool"]["entrypoints"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


@contextmanager
def executables_aside(prefix: Path | None = None, *, windows: bool | None = None) -> Iterator[list[Path]]:
    """No Windows, tira do caminho os .exe da ferramenta instalada enquanto o uv os recria.

    Quem roda `fnk-swarm update` é o Python do próprio ambiente. O Windows não apaga nem sobrescreve
    um .exe em uso, e o uv parava no meio, já sem os pacotes; renomear um .exe em uso é permitido.
    O que o uv não recriar (falhou antes de começar) volta. As sobras saem na atualização seguinte.
    """
    if not (sys.platform == "win32" if windows is None else windows):
        yield []
        return
    prefix = Path(sys.prefix) if prefix is None else prefix
    # Renomear não vale entre discos: cada .exe fica no disco em que já estava. Fora da pasta de
    # ferramentas do uv, que avisa sobre qualquer pasta estranha lá dentro.
    aside = [(exe, prefix.parent.parent) for exe in sorted((prefix / "Scripts").glob("*.exe"))]
    aside += [(exe, exe.parent) for exe in launchers(prefix)]
    moved: list[tuple[Path, Path]] = []
    for exe, folder in aside:
        for old in folder.glob(f"{exe.name}{OLD_MARK}*"):
            with suppress(OSError):  # ainda em uso: fica para a próxima
                old.unlink()
        target = folder / f"{exe.name}{OLD_MARK}{time.time_ns()}"
        with suppress(OSError):
            exe.rename(target)
            moved.append((exe, target))
    try:
        yield [target for _, target in moved]
    finally:
        for exe, target in moved:
            with suppress(OSError):
                if exe.exists() or not exe.parent.is_dir():
                    target.unlink()
                else:
                    target.rename(exe)
