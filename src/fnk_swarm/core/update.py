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
import time
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from fnk_swarm.core.paths import ensure_data_dir

DIST_NAME = "fnk-swarm"
CHECK_INTERVAL = 24 * 60 * 60  # no máximo uma consulta ao repositório por dia
TIMEOUT = 8.0
CACHE_FILE = "update-check.json"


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
        try:
            raw = metadata.distribution(DIST_NAME).read_text("direct_url.json")
        except metadata.PackageNotFoundError:
            return None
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
