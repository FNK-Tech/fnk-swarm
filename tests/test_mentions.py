"""Gatilho ativo, lista de arquivos (repos git reais) e filtro do autocomplete de `@`."""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

import pytest

from fnk_swarm.core import mentions
from fnk_swarm.core.mentions import (
    Mention,
    Trigger,
    active_trigger,
    filter_files,
    filter_mentions,
    list_files,
    mention_text,
)

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="sem git")


def git(cwd: Path, *args: str) -> None:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", *identity, *args], cwd=cwd, check=True, capture_output=True)


def touch(root: Path, *names: str) -> None:
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q")
    return path


@needs_git
def test_git_lists_tracked_and_new_but_not_ignored_or_deleted(repo):
    touch(repo, "velho.py", "apagado.py", "sub/ação com espaço.txt", "日本語/ファイル.md")
    (repo / ".gitignore").write_text("*.log\nbuild/\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "x")
    (repo / "apagado.py").unlink()
    touch(repo, "novo.py", "a.log", "build/x.js")
    assert list_files(repo) == (
        ".gitignore", "novo.py", "sub/ação com espaço.txt", "velho.py", "日本語/ファイル.md",
    )  # fmt: skip
    assert list_files(repo / "sub") == ("ação com espaço.txt",)  # relativo ao cwd


@needs_git
def test_git_ignores_nested_repos_environment_and_respects_limit(repo, monkeypatch, tmp_path):
    touch(repo, "a", "b", "c", "dentro/x")
    git(repo / "dentro", "init", "-q")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "outro"))
    assert list_files(repo) == ("a", "b", "c")
    assert list_files(repo, limit=2) == ("a", "b")


@needs_git
def test_git_worktree(repo, tmp_path):
    touch(repo, "a.py")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "x")
    worktree = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", str(worktree))
    touch(worktree, "so-aqui.py")
    assert list_files(worktree) == ("a.py", "so-aqui.py")


@pytest.fixture
def no_git(monkeypatch):
    monkeypatch.setattr(mentions.shutil, "which", lambda name: None)


def test_walk_without_git(tmp_path, no_git):
    root = tmp_path / "solta"
    touch(root, "b.txt", "sub/a b.txt", ".env.example")
    touch(root, *(f"{skip}/x" for skip in (".git", "node_modules", ".venv", "__pycache__")))
    assert list_files(root) == (".env.example", "b.txt", "sub/a b.txt")
    assert len(list_files(root, limit=2)) == 2
    assert list_files(tmp_path / "não existe") == ()


def test_walk_does_not_follow_links(tmp_path, no_git):
    root = tmp_path / "solta"
    touch(root, "a")
    touch(tmp_path, "fora/segredo")
    try:
        (root / "pasta").symlink_to(tmp_path / "fora", target_is_directory=True)
        (root / "arquivo").symlink_to(tmp_path / "fora/segredo")
    except (OSError, NotImplementedError):
        pytest.skip("links simbólicos não permitidos aqui")
    assert list_files(root) == ("a",)


def test_timeout_returns_nothing(tmp_path, monkeypatch):
    def slow(*args, timeout, **kwargs):
        raise subprocess.TimeoutExpired("git", timeout)

    touch(tmp_path, "a")
    monkeypatch.setattr(mentions.shutil, "which", lambda name: name)
    monkeypatch.setattr(mentions.subprocess, "run", slow)
    assert list_files(tmp_path) == ()


def test_filter_order():
    files = [
        "docs/app/x.md", "app/x.md", "src/meu_app.py", "src/app.py", "app.py", "app", "z/áPP.md", "n",
    ]  # fmt: skip
    assert filter_files(files, "app") == (
        "app", "app.py", "z/áPP.md", "src/app.py", "src/meu_app.py", "app/x.md", "docs/app/x.md",
    )  # fmt: skip
    assert filter_files(files, "app", limit=1) == ("app",)
    assert filter_files(files, "src/a") == filter_files(files, "src\\a") == ("src/app.py",)
    assert filter_files(files, "", limit=2) == ("n", "app")
    assert filter_files(files, "zzz") == ()


def test_filter_is_fast_with_20k_files():
    files = [f"src/módulo_{i % 100}/arquivo_{i}.py" for i in range(20_000)]
    start = time.perf_counter()
    assert len(filter_files(files, "arquivo_1", limit=10)) == 10
    assert time.perf_counter() - start < 1.0


def test_instances_come_first_only_for_numbers():
    instances = [(12, "api"), (2, "web"), (1, "agent-1")]
    files = ["1.txt", "b 1.txt"]
    assert filter_mentions(files, "1", instances) == (
        Mention("instance", "agent-1", "@1", 1),
        Mention("instance", "api", "@12", 12),
        Mention("file", "1.txt", "@1.txt"),
        Mention("file", "b 1.txt", '@"b 1.txt"'),
    )
    assert [m.label for m in filter_mentions(files, "1", instances, limit=1)] == ["agent-1"]
    assert all(m.kind == "file" for m in filter_mentions(files, "", instances))
    assert filter_mentions(files, "²", instances) == ()


def test_mention_text():
    assert mention_text("src/ação.py") == "@src/ação.py"
    assert mention_text("a b.txt") == '@"a b.txt"'


@pytest.mark.parametrize(
    ("marked", "expected"),  # `|` marca o cursor
    [
        ("/|", Trigger("/", "", 0, 1)),
        ("/co|mpact resto", Trigger("/", "co", 0, 8)),
        ("/g:a|", Trigger("/", "g:a", 0, 4)),
        ("|/co", None),
        ("/compact |", None),
        (" /co|", None),
        ("oi\n/co|", None),
        ("a/b|", None),
        ("@|", Trigger("@", "", 0, 1)),
        ("veja @src/a|pp.py já", Trigger("@", "src/a", 5, 16)),
        ("um\n@b|\ntrês", Trigger("@", "b", 3, 5)),
        ("/cmd @b|", Trigger("@", "b", 5, 7)),
        ("@um @dois|", Trigger("@", "dois", 4, 9)),
        ("日本 @ファ|", Trigger("@", "ファ", 3, 6)),
        ('@"a b|', Trigger("@", "a b", 0, 5)),
        ('@"a |b.txt" fim', Trigger("@", "a ", 0, 10)),
        ('@"a b.txt"|', None),
        ("@a |", None),
        ("email@x|", None),
        ("|", None),
        ("texto|", None),
    ],
)
def test_active_trigger(marked, expected):
    cursor = marked.index("|")
    assert active_trigger(marked.replace("|", ""), cursor) == expected


def test_cursor_out_of_range_is_clamped():
    assert active_trigger("@a", 99) == Trigger("@", "a", 0, 2)
    assert active_trigger("@a", -1) is None
