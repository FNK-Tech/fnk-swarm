"""Autocomplete de `/`: descobre os comandos e skills de cada agente e filtra a lista.

Só lê do disco o começo de cada arquivo `.md` (nada é executado) e não guarda estado: a
interface chama `discover` numa thread. A precedência segue o que os CLIs fazem de verdade:

- Claude Code 2.1: pastas do usuário vencem as do projeto; no projeto, a mais próxima do cwd
  vence as dos pais, até a raiz do repositório; skill vence comando. O nome é sempre o da
  pasta/arquivo: o `name` do frontmatter não aparece na lista do CLI.
- OpenCode 2.4: `.opencode/` e `~/.config/opencode` vencem `.claude/skills` e `.agents/skills`;
  skills são procuradas em subpastas e o comando em subpasta vira `grupo/nome`.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

HEAD_BYTES = 32 * 1024  # o frontmatter cabe folgado; o resto do arquivo não é lido
MAX_JSON_BYTES = 4 * 1024 * 1024
MAX_DEPTH = 6
MAX_DIRS = 2000  # por pasta raiz: teto contra árvores enormes e links cruzados


class SlashOrigin(StrEnum):
    LOCAL = "local"  # comando do próprio fnk-swarm
    NATIVE = "native"  # embutido no CLI
    SKILL = "skill"
    COMMAND = "command"  # arquivo .md em commands/
    PLUGIN = "plugin"


@dataclass(frozen=True)
class SlashEntry:
    name: str  # sem a barra
    description: str = ""  # texto do disco, numa linha
    origin: SlashOrigin = SlashOrigin.SKILL
    path: Path | None = None
    accepts_args: bool = True
    description_key: str = ""  # chave i18n: comandos da TUI e nativos do CLI

    @property
    def is_local(self) -> bool:
        """A TUI executa o comando; os demais são encaminhados ao CLI."""
        return self.origin is SlashOrigin.LOCAL


# Só entra aqui o que `FnkSwarmApp` sabe executar (`_on_local_command`).
LOCAL_COMMANDS = tuple(
    SlashEntry(name, origin=SlashOrigin.LOCAL, accepts_args=args, description_key=f"slash.{name}")
    for name, args in (("new", True), ("delete", True), ("diff", False), ("help", False))
)
CLAUDE_NATIVE = tuple(
    SlashEntry(name, origin=SlashOrigin.NATIVE, description_key=f"slash.{name}")
    for name in ("compact", "model")
)


def parse_local(text: str) -> tuple[str, str] | None:
    """(nome, argumentos) se `text` é, inteiro, um comando da TUI; None = vai para o agente."""
    match = re.fullmatch(r"/([a-z]+)(?:[ \t]+([^\n]*))?", text.strip())
    entry = next((e for e in LOCAL_COMMANDS if match and e.name == match[1]), None)
    if match is None or entry is None:
        return None
    args = (match[2] or "").strip()
    return None if args and not entry.accepts_args else (entry.name, args)


# --- Frontmatter -------------------------------------------------------------------------

_FIELD = re.compile(r"([A-Za-z_][\w-]*)[ \t]*:(?:[ \t]+(.*)|[ \t]*)$")
_BLOCK = re.compile(r"[|>][+\-0-9]*(?:\s+#.*)?$")
_ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)?)")
_ESCAPE = re.compile(r"\\(?:u([0-9A-Fa-f]{4})|x([0-9A-Fa-f]{2})|(.))", re.DOTALL)
_JOINERS = "‌‍"  # fazem parte de emojis e de algumas escritas


def one_line(text: str) -> str:
    """Texto numa linha só, sem ANSI, caracteres de controle nem marcas de direção."""
    chars = []
    for char in _ANSI.sub("", text):
        category = unicodedata.category(char)
        if category in ("Cc", "Cs", "Zl", "Zp"):
            chars.append(" ")
        elif category != "Cf" or char in _JOINERS:
            chars.append(char)
    return " ".join("".join(chars).split())


def _unescape(match: re.Match[str]) -> str:
    code = match[1] or match[2]
    if code:
        return chr(int(code, 16))
    return {"n": "\n", "t": "\t", "r": "\r"}.get(match[3], match[3])


def _scalar(lines: list[str]) -> str:
    """Valor YAML simples: as linhas viram uma só (a lista mostra uma linha por item)."""
    if _BLOCK.match(lines[0].strip()):
        return one_line(" ".join(lines[1:]))
    text = " ".join(line.strip() for line in lines).strip()
    if text.startswith('"'):
        match = re.match(r'"((?:[^"\\]|\\.)*)"', text)
        return one_line(_ESCAPE.sub(_unescape, match[1] if match else text[1:]))
    if text.startswith("'"):
        match = re.match(r"'((?:[^']|'')*)'", text)
        return one_line((match[1] if match else text[1:]).replace("''", "'"))
    return one_line(re.split(r"(?:^|\s)#", text, maxsplit=1)[0])


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """(campos de 1º nível, corpo). Sem `---` de fechamento, vale até a 1ª linha que não é campo."""
    lines = text.removeprefix("﻿").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines[0].rstrip() != "---":
        return {}, "\n".join(lines)
    end = next((i for i, line in enumerate(lines[1:], 1) if line.rstrip() == "---"), None)
    raw: dict[str, list[str]] = {}
    current: list[str] | None = None
    index = 1
    for index in range(1, len(lines) if end is None else end):
        line = lines[index]
        if match := _FIELD.match(line):
            current = raw[match[1].lower()] = [match[2] or ""]
        elif current is not None and line[:1] in (" ", "\t"):
            current.append(line)
        elif end is None:
            break
    else:
        index += 1  # consumiu tudo: sem fechamento, não sobra corpo
    body = lines[index if end is None else end + 1 :]
    return {key: _scalar(value) for key, value in raw.items()}, "\n".join(body)


def _first_line(body: str) -> str:
    for line in body.split("\n"):
        text = one_line(line.strip().lstrip("#"))
        if text and text.strip("-=*_` "):
            return text
    return ""


def _read_entry(path: Path, name: str, origin: SlashOrigin, claude: bool) -> SlashEntry | None:
    """Entrada de um `.md`, ou None se for ilegível, binário ou com nome que não dá para digitar."""
    if not name or one_line(name) != name or any(char.isspace() for char in name):
        return None
    try:
        if not path.is_file():  # também evita travar num FIFO
            return None
        with path.open("rb") as file:
            head = file.read(HEAD_BYTES)
    except OSError:
        return None
    if b"\0" in head:
        return None
    fields, body = parse_frontmatter(head.decode("utf-8", errors="replace"))
    if claude and fields.get("user-invocable", "").lower() == "false":
        return None  # o Claude não mostra essas skills como comando
    return SlashEntry(name, fields.get("description") or _first_line(body), origin, path)


# --- Varredura ---------------------------------------------------------------------------


def _children(folder: Path) -> list[Path]:
    try:
        return sorted(folder.iterdir(), key=lambda path: path.name)
    except OSError:
        return []


def _is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def _walk(root: Path) -> Iterator[tuple[tuple[str, ...], list[Path]]]:
    """(partes relativas, arquivos) de cada pasta. Segue links, mas nunca volta a um ancestral."""
    budget = MAX_DIRS
    stack: list[tuple[Path, tuple[str, ...], frozenset[str]]] = [(root, (), frozenset())]
    while stack and budget:
        budget -= 1
        folder, parts, ancestors = stack.pop()
        real = os.path.realpath(folder)
        if real in ancestors:
            continue
        files, folders = [], []
        for child in _children(folder):
            (folders if _is_dir(child) else files).append(child)
        yield parts, files
        if len(parts) < MAX_DEPTH:
            seen = ancestors | {real}
            stack.extend((child, (*parts, child.name), seen) for child in reversed(folders))


def _skills(root: Path, origin=SlashOrigin.SKILL, prefix="") -> Iterator[SlashEntry | None]:
    """Skills do Claude: só `<root>/<nome>/SKILL.md`, sem subpastas."""
    for folder in _children(root):
        yield _read_entry(folder / "SKILL.md", prefix + folder.name, origin, claude=True)


def _deep_skills(root: Path) -> Iterator[SlashEntry | None]:
    """Skills do OpenCode: `SKILL.md` em qualquer profundidade; o nome é o da pasta."""
    for parts, files in _walk(root):
        for path in files:
            if parts and path.name == "SKILL.md":
                yield _read_entry(path, parts[-1], SlashOrigin.SKILL, claude=False)


def _commands(
    root: Path, separator=":", origin=SlashOrigin.COMMAND, prefix="", claude=True
) -> Iterator[SlashEntry | None]:
    for parts, files in _walk(root):
        skill = next((path for path in files if path.name == "SKILL.md"), None)
        if claude and parts and skill:  # commands/<nome>/SKILL.md vale como o comando <nome>
            yield _read_entry(skill, prefix + separator.join(parts), origin, claude)
            continue
        for path in files:
            if path.suffix.lower() == ".md":
                name = prefix + separator.join((*parts, path.stem))
                yield _read_entry(path, name, origin, claude)


def project_dirs(cwd: Path, home: Path) -> tuple[Path, ...]:
    """Do cwd até a raiz do repositório (pasta com `.git`, que num worktree é arquivo).

    Fora de um repositório o Claude sobe pelos pais; aqui, no máximo até antes de `home`.
    """
    cwd = Path(os.path.abspath(cwd))
    chain: list[Path] = []
    for folder in (cwd, *cwd.parents):
        if chain and folder == home:
            break
        chain.append(folder)
        if os.path.lexists(folder / ".git"):
            break
    return tuple(chain)


# --- Settings e plugins do Claude -------------------------------------------------------------------


def _read_json(path: Path) -> dict:
    try:
        if not path.is_file() or path.stat().st_size > MAX_JSON_BYTES:
            return {}
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _claude_setting(key: str, home: Path, projects: Sequence[Path]) -> dict[str, object]:
    """Mapa `key` das settings do Claude; o projeto, e nele o `settings.local`, vence o usuário."""
    files = [home / ".claude" / "settings.json"]
    for folder in reversed(projects):
        files += [folder / ".claude" / name for name in ("settings.json", "settings.local.json")]
    merged: dict[str, object] = {}
    for path in files:
        value = _read_json(path).get(key)
        if isinstance(value, dict):
            merged.update(value)
    return merged


def _plugin_folders(root: Path, manifest: dict, kind: str) -> list[Path]:
    """`skills/` ou `commands/` do plugin mais as pastas do manifesto, sem sair do plugin."""
    extra = manifest.get(kind)
    extra = [extra] if isinstance(extra, str) else extra if isinstance(extra, list) else []
    folders = [root / kind]
    base = os.path.realpath(root)
    for item in extra:
        if not isinstance(item, str) or "\0" in item:
            continue
        folder = root / item
        if Path(os.path.realpath(folder)).is_relative_to(base) and folder not in folders:
            folders.append(folder)
    return folders


def _plugins(home: Path, projects: Sequence[Path]) -> Iterator[SlashEntry | None]:
    """Só plugins do registro de instalados e ligados nas settings; o cache nunca é varrido."""
    enabled = _claude_setting("enabledPlugins", home, projects)
    claude = home / ".claude"
    installed = _read_json(claude / "plugins" / "installed_plugins.json").get("plugins")
    for key, installs in sorted(installed.items() if isinstance(installed, dict) else ()):
        if enabled.get(key) is not True or not isinstance(installs, list):
            continue
        root = _install_path(installs, projects[0])
        if root is None:
            continue
        manifest = _read_json(root / ".claude-plugin" / "plugin.json")
        name = manifest.get("name")
        prefix = f"{name if isinstance(name, str) and name else key.split('@')[0]}:"
        for folder in _plugin_folders(root, manifest, "skills"):
            yield from _skills(folder, SlashOrigin.PLUGIN, prefix)
        for folder in _plugin_folders(root, manifest, "commands"):
            yield from _commands(folder, origin=SlashOrigin.PLUGIN, prefix=prefix)


def _install_path(installs: list, cwd: Path) -> Path | None:
    """Instalação que vale neste cwd: a do projeto antes da do usuário."""
    user: Path | None = None
    for item in installs:
        if not isinstance(item, dict) or not isinstance(item.get("installPath"), str):
            continue
        path = Path(item["installPath"])
        project = item.get("projectPath")
        if not isinstance(project, str):
            user = user or path
        elif cwd.is_relative_to(project):
            return path
    return user


# --- API ---------------------------------------------------------------------------------


def discover(agent: str, cwd: Path, home: Path | None = None) -> tuple[SlashEntry, ...]:
    """Comandos e skills de `agent` em `cwd`: os da TUI, os nativos e o resto por nome."""
    home = Path.home() if home is None else home
    projects = project_dirs(cwd, home)
    found: list[Iterable[SlashEntry | None]] = []  # o primeiro a trazer um nome vence
    native: tuple[SlashEntry, ...] = ()
    if agent == "claude":
        native = CLAUDE_NATIVE
        roots = [folder / ".claude" for folder in (home, *projects)]
        overrides = _claude_setting("skillOverrides", home, projects)
        found += [
            (skill for skill in _skills(root / "skills") if skill and overrides.get(skill.name) != "off")
            for root in roots
        ]
        found += [_commands(root / "commands") for root in roots]
        found.append(_plugins(home, projects))
    elif agent == "opencode":
        config = [folder / ".opencode" for folder in projects] + [home / ".config" / "opencode"]
        for root in config:
            found += [_commands(root / k, "/", claude=False) for k in ("commands", "command")]
        for root in config:
            found += [_deep_skills(root / kind) for kind in ("skills", "skill")]
        for kind in (".agents", ".claude"):
            found += [_deep_skills(folder / kind / "skills") for folder in (*projects, home)]

    disk: dict[str, SlashEntry] = {}
    for entries in found:
        for entry in entries:
            if entry is not None:
                disk.setdefault(entry.name, entry)
    return _ordered(LOCAL_COMMANDS, native, disk)


def _ordered(
    local: Iterable[SlashEntry], native: Iterable[SlashEntry], others: dict[str, SlashEntry]
) -> tuple[SlashEntry, ...]:
    """TUI, nativos e o resto em ordem alfabética, sem repetir nomes (a TUI sempre vence)."""
    result = {entry.name: entry for entry in local}
    for entry in native:
        if entry.name not in others:
            result.setdefault(entry.name, entry)
    for name in sorted(others, key=lambda name: (fold(name), name)):
        result.setdefault(name, others[name])
    return tuple(result.values())


def merge_cli_commands(
    entries: Iterable[SlashEntry],
    slash_commands: Iterable[str] | None,
    skills: Iterable[str] = (),
    terminal_commands: Iterable[str] = (),
) -> tuple[SlashEntry, ...]:
    """Junta o evento `system/init` do Claude ao que veio do disco.

    O CLI define o que existe; o disco dá descrição e caminho. `terminal_commands` são os que só
    funcionam no terminal interativo: ficam de fora. Sem a lista do CLI, nada muda.
    """
    entries = tuple(entries)
    names = {name.removeprefix("/") for name in slash_commands or () if isinstance(name, str)}
    if not names:
        return entries
    names -= {name.removeprefix("/") for name in terminal_commands if isinstance(name, str)}
    skill_names = {name for name in skills if isinstance(name, str)}
    known = {entry.name: entry for entry in entries if not entry.is_local}
    others: dict[str, SlashEntry] = {}
    for name in names:
        if name.startswith("__") or not name or any(char.isspace() for char in name):
            continue  # `__x` é uso interno do CLI
        if name in known:
            others[name] = known[name]
        elif name in skill_names:
            origin = SlashOrigin.PLUGIN if ":" in name else SlashOrigin.SKILL
            others[name] = SlashEntry(name, origin=origin)
        else:
            others[name] = SlashEntry(name, origin=SlashOrigin.NATIVE)
    native = [others.pop(e.name) for e in known.values() if e.description_key and e.name in others]
    return _ordered((entry for entry in entries if entry.is_local), native, others)


def fold(text: str) -> str:
    """Forma de comparação: sem diferenciar maiúsculas nem acentos."""
    if text.isascii():
        return text.lower()
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def filter_entries(
    entries: Iterable[SlashEntry], query: str, recent: Sequence[str] = (), limit: int | None = None
) -> tuple[SlashEntry, ...]:
    """Exato, prefixo, prefixo de segmento (`:`, `-`) e substring do nome, nessa ordem.

    No empate, os de `recent` (o mais recente primeiro) sobem; depois vale a ordem de entrada.
    """
    wanted = fold(query.strip().removeprefix("/"))
    recency: dict[str, int] = {}
    for position, name in enumerate(recent):
        recency.setdefault(name, position)
    ranked = []
    for order, entry in enumerate(entries):
        name = fold(entry.name)
        if name == wanted:
            rank = 0
        elif name.startswith(wanted):
            rank = 1
        elif f":{wanted}" in name or f"-{wanted}" in name:
            rank = 2
        elif wanted in name:
            rank = 3
        else:
            continue
        ranked.append((rank, recency.get(entry.name, len(recency)), order, entry))
    ranked.sort(key=lambda item: item[:3])
    return tuple(item[3] for item in ranked[:limit])
