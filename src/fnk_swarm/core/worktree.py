"""Git worktree por instância: cada agente trabalha numa pasta e numa branch próprias.

Os worktrees ficam em `<user_data_dir>/worktrees/<repo>-<hash>/<slug>`, na branch `fnk/<slug>`
criada do HEAD atual. `remove` nunca usa `--force`: na dúvida, a pasta e a branch ficam.

Funções bloqueantes (chamam o git): na TUI, use `asyncio.to_thread`.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import threading
import unicodedata
from dataclasses import dataclass
from itertools import count
from pathlib import Path

from fnk_swarm.core.paths import ensure_data_dir, worktrees_dir

BRANCH_PREFIX = "fnk/"
SLUG_MAX = 40
TIMEOUT = 20.0
CHECKOUT_TIMEOUT = 300.0  # criar/remover a pasta de um repositório grande demora
# Nomes que o Windows não aceita como pasta.
_RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)")
_create_lock = threading.Lock()  # duas instâncias ao mesmo tempo não disputam o mesmo slug


class WorktreeError(RuntimeError):
    """Não deu para criar. `reason`: no_git | not_repo | no_commit | no_data_dir | failed."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail


@dataclass(frozen=True)
class Worktree:
    path: Path  # raiz do worktree
    cwd: Path  # onde o agente roda: a mesma subpasta de onde o app foi aberto, se existir
    branch: str
    base: str  # commit de onde a branch saiu
    repo: Path  # raiz do checkout original


@dataclass(frozen=True)
class Removal:
    """O que `remove` apagou; o que ficou guarda trabalho (ou o git recusou apagar)."""

    path_removed: bool
    branch_removed: bool


def _git(cwd: Path, *args: str, timeout: float = TIMEOUT) -> subprocess.CompletedProcess[str]:
    git = shutil.which("git")
    if git is None:
        raise WorktreeError("no_git")
    # GIT_DIR e afins herdados (ex.: app aberto de um hook) apontariam para outro repositório.
    env = {k: v for k, v in os.environ.items()
           if k not in {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX", "GIT_COMMON_DIR"}}
    env |= {"GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}  # sem perguntas; mensagens em inglês
    try:
        return subprocess.run(
            [git, *args], cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise WorktreeError("failed", str(exc)) from exc


def _last_line(text: str) -> str:
    lines = text.strip().splitlines()
    return lines[-1].strip() if lines else ""


def slugify(name: str) -> str:
    """Nome livre -> `[a-z0-9-]`, válido como pasta (nos três SOs) e como branch."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:SLUG_MAX].strip("-")
    if not slug:
        return "agent"  # só CJK, emoji...: a colisão é resolvida com o sufixo
    return f"agent-{slug}" if _RESERVED.fullmatch(slug) else slug


def current_branch(cwd: Path) -> str:
    """Branch atual de `cwd`, ou vazio (fora de um repo, HEAD solto, sem git)."""
    try:
        return _git(cwd, "branch", "--show-current").stdout.strip()
    except WorktreeError:
        return ""


def _branch_exists(repo: Path, branch: str) -> bool:
    return _git(repo, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}").returncode == 0


def create(cwd: Path, data_dir: Path | None, name: str) -> Worktree:
    """Cria o worktree da instância `name` a partir do HEAD de `cwd`, ou levanta WorktreeError."""
    if data_dir is None:
        raise WorktreeError("no_data_dir")
    found = _git(cwd, "rev-parse", "--show-toplevel", "--show-prefix")
    if found.returncode != 0:
        if "not a git repository" in found.stderr:
            raise WorktreeError("not_repo")
        raise WorktreeError("failed", _last_line(found.stderr))
    top, _, prefix = found.stdout.partition("\n")
    repo, prefix = Path(top), prefix.strip("\r\n")
    head = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    if head.returncode != 0:
        raise WorktreeError("no_commit")
    base = head.stdout.strip()

    digest = hashlib.sha256(str(repo).encode("utf-8", "replace")).hexdigest()[:8]
    parent = worktrees_dir(data_dir).resolve() / f"{slugify(repo.name)}-{digest}"
    slug = slugify(name)
    with _create_lock:
        try:
            ensure_data_dir(data_dir)
            ensure_data_dir(parent)
        except OSError as exc:
            raise WorktreeError("failed", str(exc)) from exc
        for n in count(1):
            candidate = slug if n == 1 else f"{slug}-{n}"
            path, branch = parent / candidate, BRANCH_PREFIX + candidate
            if not path.exists() and not _branch_exists(repo, branch):
                break
        tree = Worktree(path, path, branch, base, repo)
        try:
            added = _git(repo, "worktree", "add", "-b", branch, str(path), base, timeout=CHECKOUT_TIMEOUT)
            error = _last_line(added.stderr) if added.returncode != 0 else None
        except WorktreeError as exc:
            error = exc.detail
        if error is not None:
            # Um hook post-checkout que falha deixa a pasta criada: limpa o que der, sem forçar.
            remove(tree)
            raise WorktreeError("failed", error)
    inner = path / prefix if prefix else path
    return Worktree(path, inner if inner.is_dir() else path, branch, base, repo)


def _is_disposable(tree: Worktree) -> bool:
    """Nada a perder na pasta: sem alteração, sem arquivo fora do git e sem commit solto."""
    # Opções explícitas: `status.showUntrackedFiles=no` esconderia arquivos novos. Os ignorados
    # (.env, dados gerados) também contam, porque apagar a pasta os perderia de vez.
    status = _git(tree.path, "status", "--porcelain", "--untracked-files=all", "--ignored",
                  "--ignore-submodules=none")
    if status.returncode != 0 or status.stdout.strip():
        return False
    if _git(tree.path, "symbolic-ref", "--quiet", "HEAD").returncode == 0:
        return True  # numa branch: os commits continuam nela
    head = _git(tree.path, "rev-parse", "--verify", "HEAD")
    return head.returncode == 0 and head.stdout.strip() == tree.base


def remove(tree: Worktree) -> Removal:
    """Apaga o worktree se estiver limpo e a branch se não tiver commit além da base.

    Só chame com o processo do agente já parado. Nunca levanta: erro = mantém.
    """
    path_removed = False
    try:
        if not tree.path.is_dir() or not _is_disposable(tree):
            return Removal(False, False)
        removed = _git(tree.repo, "worktree", "remove", str(tree.path), timeout=CHECKOUT_TIMEOUT)
        path_removed = removed.returncode == 0
        if not path_removed:
            return Removal(False, False)
        if not _branch_exists(tree.repo, tree.branch):
            return Removal(True, True)  # o agente renomeou ou apagou a branch
        ahead = _git(tree.repo, "rev-list", "--count", f"{tree.base}..refs/heads/{tree.branch}")
        if ahead.returncode != 0 or ahead.stdout.strip() != "0":
            return Removal(True, False)
        deleted = _git(tree.repo, "branch", "-D", tree.branch)
        return Removal(True, deleted.returncode == 0)
    except (WorktreeError, OSError):
        return Removal(path_removed, False)
