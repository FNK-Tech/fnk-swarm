"""Descoberta, frontmatter, junção com o init do CLI e filtro do autocomplete de `/`."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from fnk_swarm.core.slash import (
    SlashEntry,
    SlashOrigin,
    discover,
    filter_entries,
    merge_cli_commands,
    parse_frontmatter,
)


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    (path / ".git").mkdir(parents=True)
    return path


def write(path: Path, text: str = "corpo") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def doc(description: str, extra: str = "") -> str:
    return f"---\n{extra}description: {description}\n---\ncorpo\n"


def link(source: Path, target: Path) -> None:
    source.parent.mkdir(parents=True, exist_ok=True)
    try:
        source.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("links simbólicos não permitidos aqui")


def found(agent: str, cwd: Path, home: Path) -> dict[str, SlashEntry]:
    entries = discover(agent, cwd, home)
    assert len({entry.name for entry in entries}) == len(entries)
    return {entry.name: entry for entry in entries}


LOCAL = ["clear", "diff", "skills", "reload", "help"]


@pytest.mark.parametrize("agent", ["codex", "gemini", "aider", "outro"])
def test_other_agents_only_have_tui_commands(agent, home, repo):
    write(home / ".claude/skills/a/SKILL.md")
    entries = discover(agent, repo, home)
    assert [entry.name for entry in entries] == LOCAL
    assert all(e.is_local and e.description_key == f"slash.{e.name}" for e in entries)


def test_claude_finds_skills_commands_and_natives(home, repo):
    skill = write(home / ".claude/skills/pasta/SKILL.md", doc("da skill", "name: outro-nome\n"))
    write(repo / ".claude/commands/grupo/ola.md", doc("oi"))
    write(repo / ".claude/commands/a/b/c.md")
    write(repo / ".claude/commands/como-skill/SKILL.md", doc("x"))
    write(repo / ".claude/skills/fora/dentro/SKILL.md")  # o Claude não desce
    write(repo / ".claude/skills/oculta/SKILL.md", doc("x", "user-invocable: false\n"))
    write(repo / ".claude/commands/leia.txt")
    entries = found("claude", repo, home)
    assert list(entries) == [*LOCAL, "compact", "model", "a:b:c", "como-skill", "grupo:ola", "pasta"]
    assert entries["pasta"] == SlashEntry("pasta", "da skill", SlashOrigin.SKILL, skill)
    assert entries["grupo:ola"].origin is SlashOrigin.COMMAND
    assert entries["compact"].origin is SlashOrigin.NATIVE
    assert entries["a:b:c"].description == "corpo"


def test_claude_precedence(home, repo):
    """Confirmado no CLI: usuário > projeto, perto > longe, skill > comando."""
    sub = repo / "sub"
    for name in ("s", "mix"):
        write(repo / f".claude/skills/{name}/SKILL.md", doc("skill raiz"))
    write(home / ".claude/skills/s/SKILL.md", doc("skill usuário"))
    write(home / ".claude/commands/mix.md", doc("comando usuário"))
    write(home / ".claude/commands/c.md", doc("comando usuário"))
    write(repo / ".claude/commands/c.md", doc("comando raiz"))
    write(repo / ".claude/skills/nivel/SKILL.md", doc("raiz"))
    write(sub / ".claude/skills/nivel/SKILL.md", doc("sub"))
    entries = found("claude", sub, home)
    assert entries["s"].description == "skill usuário"
    assert entries["mix"].description == "skill raiz"
    assert entries["c"].description == "comando usuário"
    assert entries["nivel"].description == "sub"


def test_parents_stop_at_the_repo_root_or_worktree(tmp_path, home, repo):
    write(tmp_path / ".claude/skills/acima/SKILL.md")
    write(repo / ".claude/skills/principal/SKILL.md")
    worktree = repo / ".claude/worktrees/wt"
    write(worktree / ".git", "gitdir: x")
    write(worktree / ".claude/skills/do-wt/SKILL.md")
    assert "acima" not in found("claude", repo, home)
    entries = found("claude", worktree, home)
    assert "do-wt" in entries and "principal" not in entries


def test_outside_a_repo_parents_are_read_up_to_home(home):
    write(home / "a/.claude/skills/do-pai/SKILL.md", doc("pai"))
    write(home.parent / ".claude/skills/acima/SKILL.md")
    (home / "a/b").mkdir()
    entries = found("claude", home / "a/b", home)
    assert "do-pai" in entries and "acima" not in entries


def test_skills_turned_off_in_settings_are_hidden(home, repo):
    for name in ("ligada", "desligada"):
        write(home / f".claude/skills/{name}/SKILL.md")
    write(home / ".claude/settings.json", json.dumps({"skillOverrides": {"desligada": "off"}}))
    entries = found("claude", repo, home)
    assert "ligada" in entries and "desligada" not in entries


def test_local_command_beats_cli(home, repo):
    write(home / ".claude/skills/clear/SKILL.md", doc("outra"))
    assert found("claude", repo, home)["clear"].is_local


def test_opencode_folders_and_names(home, repo):
    for kind in ("skill", "skills"):
        write(home / f".config/opencode/{kind}/g-{kind}/SKILL.md")
        write(repo / f".opencode/{kind}/fundo/p-{kind}/SKILL.md")
    for kind in ("command", "commands"):
        write(home / f".config/opencode/{kind}/g-{kind}.md")
        write(repo / f".opencode/{kind}/grupo/p-{kind}.md")
    for base in (home, repo):
        for kind in (".claude", ".agents"):
            write(base / kind / f"skills/{base.name}{kind[1:]}/SKILL.md")
    write(home / ".claude/commands/so-claude.md")
    write(home / ".claude/skills/dup/SKILL.md", doc("claude"))
    write(home / ".config/opencode/skills/dup/SKILL.md", doc("opencode"))
    write(home / ".config/opencode/commands/dupc.md", doc("global"))
    write(repo / ".opencode/commands/dupc.md", doc("projeto"))
    entries = found("opencode", repo, home)
    assert set(entries) - set(LOCAL) == {
        "g-skill", "g-skills", "p-skill", "p-skills", "g-command", "g-commands",
        "grupo/p-command", "grupo/p-commands", "homeclaude", "homeagents", "repoclaude",
        "repoagents", "dup", "dupc",
    }  # fmt: skip
    assert entries["dup"].description == "opencode"
    assert entries["dupc"].description == "projeto"


# --- Plugins ---


def install(home: Path, key: str, version: str = "2", **extra) -> Path:
    root = home / f".claude/plugins/cache/loja/{key.split('@')[0]}/{version}"
    registry = home / ".claude/plugins/installed_plugins.json"
    data = json.loads(registry.read_text(encoding="utf-8")) if registry.exists() else {"plugins": {}}
    data["plugins"].setdefault(key, []).append({"installPath": str(root), **extra})
    write(registry, json.dumps(data))
    return root


def enable(base: Path, plugins: dict[str, bool], name: str = "settings.json") -> None:
    write(base / ".claude" / name, json.dumps({"enabledPlugins": plugins}))


def test_only_installed_and_enabled_plugins(home, repo):
    root = install(home, "bom@loja")
    write(root / "skills/usar/SKILL.md", doc("plugin"))
    write(root / "commands/grupo/cmd.md")
    write(root / "extra/mais/SKILL.md")
    write(root.parent / "1/skills/antiga/SKILL.md")  # versão velha no cache
    write(home / ".claude/fora/fuga/SKILL.md")
    write(
        root / ".claude-plugin/plugin.json",
        json.dumps({"name": "apelido", "skills": ["./extra", "../../../../../fora", 3]}),
    )
    write(install(home, "off@loja") / "skills/x/SKILL.md")
    write(install(home, "sem-config@loja") / "skills/x/SKILL.md")
    enable(home, {"bom@loja": True, "off@loja": False})
    entries = found("claude", repo, home)
    plugins = {name for name, entry in entries.items() if entry.origin is SlashOrigin.PLUGIN}
    assert plugins == {"apelido:usar", "apelido:grupo:cmd", "apelido:mais"}
    enable(repo, {"bom@loja": False}, "settings.local.json")
    assert "apelido:usar" not in found("claude", repo, home)


def test_plugin_scope_follows_the_project(home, repo, tmp_path):
    other = write(tmp_path / "outro/.git").parent
    enable(home, {"p@loja": True})
    write(install(home, "p@loja", "1", projectPath=str(repo)) / "skills/do-projeto/SKILL.md")
    assert "p:do-projeto" in found("claude", repo, home)
    assert "p:do-projeto" not in found("claude", other, home)
    write(install(home, "p@loja", "2", scope="user") / "skills/do-usuario/SKILL.md")
    assert "p:do-projeto" in found("claude", repo, home)
    assert "p:do-usuario" in found("claude", other, home)


@pytest.mark.parametrize("bad", ["", "{", "[]", '{"plugins": 3}', '{"plugins": {"a@b": [1]}}'])
def test_broken_plugin_registry_is_ignored(bad, home, repo):
    write(home / ".claude/plugins/installed_plugins.json", bad)
    enable(home, {"a@b": True})
    assert "compact" in found("claude", repo, home)


# --- Frontmatter ---


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("simples # comentário", "simples"),
        ("C#: usa a: b", "C#: usa a: b"),
        ('"aspas \\"duplas\\" \\u00e9 # x"', 'aspas "duplas" é # x'),
        ("'d''água'", "d'água"),
        (">\n  uma\n  linha", "uma linha"),
        (">-\n  uma\n\n  linha", "uma linha"),
        ("|\n  uma\n  linha: sim", "uma linha: sim"),
        ("começo\n  continua", "começo continua"),
        ("\n  na linha de baixo", "na linha de baixo"),
        ('"a\\e[31m\x1b[31mb\x07c‮"', "ae[31mb c"),
        ("日本語 👩‍💻", "日本語 👩‍💻"),
    ],
)
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_frontmatter_values(raw, expected, newline):
    text = f"---\nname: x\ndescription: {raw}\nlicense: MIT\n---\n# Corpo\n"
    fields, body = parse_frontmatter("﻿" + text.replace("\n", newline))
    assert fields == {"name": "x", "description": expected, "license": "MIT"}
    assert body == "# Corpo\n"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("\n\n## Título útil\nresto", "Título útil"),
        ("---\nname: x\n---\n\n# Título\n", "Título"),
        ("---\ndescription: sem fim\n\ncorpo", "sem fim"),
        ("---\nname: x\n\n# Título\n", "Título"),
        ("---\nname: x", ""),
        ("---", ""),
        ("", ""),
    ],
)
def test_missing_or_incomplete_frontmatter(text, expected, home, repo):
    write(home / ".claude/commands/x.md", text)
    assert found("claude", repo, home)["x"].description == expected


def test_bad_files_do_not_break_discovery(home, repo):
    skills = home / ".claude/skills"
    write(skills / "boa/SKILL.md", doc("ok"))
    (skills / "binaria").mkdir()
    (skills / "binaria/SKILL.md").write_bytes(b"---\0\xff")
    (skills / "latin").mkdir()
    (skills / "latin/SKILL.md").write_bytes(b"---\ndescription: a\xe7\n---\n")
    (skills / "pasta/SKILL.md").mkdir(parents=True)
    (skills / "vazia").mkdir()
    write(skills / "com espaco/SKILL.md")
    write(skills / "enorme/SKILL.md", doc("grande") + "x" * 5_000_000)
    write(home / ".claude/commands", "não é pasta")
    entries = found("claude", repo, home)
    assert set(entries) - set(LOCAL) == {"compact", "model", "boa", "latin", "enorme"}
    assert entries["enorme"].description == "grande"


def test_symlinks_work_and_do_not_loop(tmp_path, home, repo):
    target = write(tmp_path / "longe/SKILL.md", doc("via link")).parent
    link(home / ".claude/skills/ligada", target)
    link(home / ".claude/skills/quebrada", tmp_path / "nada")
    commands = home / ".claude/commands"
    write(commands / "g/ok.md")
    link(commands / "g/volta", commands)
    write(repo / ".opencode/skills/fundo/SKILL.md")
    link(repo / ".opencode/skills/fundo/volta", repo / ".opencode/skills")
    entries = found("claude", repo, home)
    assert entries["ligada"].description == "via link"
    assert set(entries) - set(LOCAL) == {"compact", "model", "ligada", "g:ok"}
    assert "fundo" in found("opencode", repo, home)


# --- Junção com o init ---


def test_merge_with_cli_list(home, repo):
    write(home / ".claude/skills/viva/SKILL.md", doc("do disco"))
    write(home / ".claude/skills/morta/SKILL.md")
    entries = discover("claude", repo, home)
    merged = merge_cli_commands(
        entries,
        ["viva", "viva", "clear", "compact", "nova", "org:skill", "usage", "color", "__interno"],
        skills=["viva", "nova", "org:skill"],
        terminal_commands=["color"],
    )
    assert [e.name for e in merged] == [*LOCAL, "compact", "nova", "org:skill", "usage", "viva"]
    by_name = {entry.name: entry for entry in merged}
    assert by_name["clear"].is_local
    assert by_name["viva"].description == "do disco" and by_name["viva"].path
    assert by_name["nova"].origin is SlashOrigin.SKILL
    assert by_name["org:skill"].origin is SlashOrigin.PLUGIN
    assert by_name["usage"].origin is SlashOrigin.NATIVE
    assert merge_cli_commands(entries, None) == merge_cli_commands(entries, []) == entries


# --- Filtro ---


def names(query: str, options: list[str], **kwargs) -> list[str]:
    return [e.name for e in filter_entries([SlashEntry(n) for n in options], query, **kwargs)]


def test_filter_ranks():
    options = ["xrevx", "code-rev", "g:review", "review", "rev", "nada"]
    assert names("REV", options) == ["rev", "review", "code-rev", "g:review", "xrevx"]
    assert names("/rev", options, limit=2) == ["rev", "review"]
    assert names("zzz", options) == []


def test_filter_ignores_accents_and_uses_recent_only_on_ties():
    assert names("acao", ["Ação"]) == ["Ação"]
    assert names("AÇÃO", ["acao"]) == ["acao"]
    assert names("한", ["한국어"]) == ["한국어"]
    options = ["ab", "ac", "ad", "a"]
    assert names("a", options, recent=["ad", "ac", "ad"]) == ["a", "ad", "ac", "ab"]
    assert names("", options, recent=["a"]) == ["a", "ab", "ac", "ad"]


def test_filter_is_fast_with_500_entries():
    entries = [SlashEntry(f"grupo:ação-{i}") for i in range(500)]
    start = time.perf_counter()
    assert len(filter_entries(entries, "acao")) == 500
    assert time.perf_counter() - start < 0.25
