"""Autocomplete de `@`: arquivos do cwd e instâncias por número; e o gatilho ativo no texto.

Só nomes de arquivo: o conteúdo nunca é lido. Sem estado global: a interface chama
`list_files` numa thread e guarda o resultado.
"""

from __future__ import annotations

import heapq
import os
import re
import shutil
import subprocess
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from fnk_swarm.core.slash import fold

GIT_TIMEOUT = 5.0
MAX_FILES = 50_000
_ODD_BUT_VALID = "\u3000\u00a0\u200c\u200d"
SKIP_DIRS = frozenset({".git", "node_modules", ".venv", "__pycache__"})


@dataclass(frozen=True)
class Trigger:
    kind: Literal["/", "@"]
    query: str  # o que foi digitado entre o gatilho e o cursor
    start: int  # text[start:end] é o trecho a substituir (inclui o gatilho)
    end: int


@dataclass(frozen=True)
class Mention:
    kind: Literal["instance", "file"]
    label: str  # caminho, ou nome da instância
    insert: str  # texto a inserir, já com o `@`
    number: int | None = None


def active_trigger(text: str, cursor: int) -> Trigger | None:
    """Gatilho sob o cursor. `/` só no início do campo; `@` no início ou após espaço/quebra."""
    cursor = max(0, min(cursor, len(text)))
    before = text[:cursor]
    if match := re.fullmatch(r"/(\S*)", before):
        return Trigger("/", match[1], 0, _token_end(text, cursor))
    # Caminho com espaço: `@"a b` continua ativo até fechar as aspas.
    if match := re.search(r'(?<!\S)@(?:"([^"\r\n]*)|([^\s"]*))\Z', before):
        quoted = match[1] is not None
        end = _token_end(text, cursor, stop='"')
        if quoted and text[end : end + 1] == '"':
            end += 1
        return Trigger("@", match[1] if quoted else match[2], match.start(), end)
    return None


def _token_end(text: str, position: int, stop: str = "") -> int:
    while position < len(text) and not text[position].isspace() and text[position] not in stop:
        position += 1
    return position


def list_files(
    cwd: Path, timeout: float = GIT_TIMEOUT, limit: int = MAX_FILES
) -> tuple[str, ...]:
    """Arquivos do cwd, relativos a ele e com `/` em todo SO, respeitando o .gitignore.

    Fora de um repositório (ou sem git), varre a pasta. Estourou o tempo: lista vazia.
    """
    try:
        files = _git_files(cwd, timeout)
    except subprocess.TimeoutExpired:
        return ()
    if files is None:
        files = _walk_files(cwd, limit)
    return tuple(sorted(filter(_typeable, files))[:limit])


def _typeable(path: str) -> bool:
    """`pasta/` é um repositório aninhado; controle e bytes fora do UTF-8 não cabem no prompt."""
    if path.endswith("/"):
        return False
    # Espaços Unicode e emojis compostos não são "printable", mas valem.
    return path.isprintable() or all(c.isprintable() or c in _ODD_BUT_VALID for c in path)


def _git_files(cwd: Path, timeout: float) -> set[str] | None:
    """None quando não há git ou o cwd não está num repositório."""
    git = shutil.which("git")
    if git is None:
        return None
    # GIT_DIR e afins do ambiente apontariam para outro repositório.
    drop = {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX"}
    env = {key: value for key, value in os.environ.items() if key.upper() not in drop}
    env["GIT_OPTIONAL_LOCKS"] = "0"

    def ls(*args: str) -> set[str] | None:
        # fsmonitor desligado: a config de um repositório não pode fazer o git rodar um programa.
        command = [git, "-c", "core.fsmonitor=false", "ls-files", *args, "-z"]
        try:
            result = subprocess.run(
                command,
                cwd=cwd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError:
            return None
        if result.returncode != 0:
            return None
        names = result.stdout.decode("utf-8", errors="surrogateescape").split("\0")
        return {name for name in names if name}

    files = ls("--cached", "--others", "--exclude-standard")
    if files is None:
        return None
    return files - (ls("--deleted") or set())


def _walk_files(cwd: Path, limit: int) -> list[str]:
    files: list[str] = []
    for folder, folders, names in os.walk(cwd, followlinks=False):
        folders[:] = sorted(name for name in folders if name not in SKIP_DIRS)
        base = Path(folder)
        for name in sorted(names):
            path = base / name
            if path.is_symlink():
                continue  # poderia apontar para fora da pasta
            files.append(path.relative_to(cwd).as_posix())
            if len(files) >= limit:
                return files
    return files


def filter_files(files: Iterable[str], query: str, limit: int = 50) -> tuple[str, ...]:
    """Nome exato, prefixo e substring do nome; depois prefixo e substring do caminho.

    No empate, o caminho mais curto primeiro. Sem diferenciar maiúsculas nem acentos.
    """
    wanted = fold(query.replace("\\", "/").removeprefix("./"))

    def ranked():
        for path in files:
            folded = fold(path)
            if wanted not in folded:
                continue
            name = folded.rpartition("/")[2]
            position = name.find(wanted)
            if position == 0:
                rank = 0 if name == wanted else 1
            elif position > 0:
                rank = 2
            else:
                rank = 3 if folded.startswith(wanted) else 4
            yield rank, len(path), path

    return tuple(item[2] for item in heapq.nsmallest(limit, ranked()))


def mention_text(path: str) -> str:
    """`@caminho`, com aspas se houver espaço (sintaxe aceita pelo Claude Code)."""
    return f'@"{path}"' if any(char.isspace() for char in path) else f"@{path}"


def filter_mentions(
    files: Iterable[str],
    query: str,
    instances: Sequence[tuple[int, str]] = (),
    limit: int = 50,
) -> tuple[Mention, ...]:
    """Com um número digitado, as instâncias (número, nome) vêm antes dos arquivos."""
    found: list[Mention] = []
    if query.isascii() and query.isdigit():
        matches = [pair for pair in instances if str(pair[0]).startswith(query)]
        matches.sort(key=lambda pair: pair[0])  # o número exato é sempre o menor
        found = [Mention("instance", name, f"@{number}", number) for number, name in matches]
    found = found[:limit]
    paths = filter_files(files, query, limit - len(found))
    return (*found, *(Mention("file", path, mention_text(path)) for path in paths))
