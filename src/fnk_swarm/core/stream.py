"""Eventos stream-json do Claude Code -> passos para exibir (funções puras, sem Textual).

`assistant_items` devolve os textos e as ferramentas iniciadas por um evento, na ordem;
`tool_outcomes`, as que terminaram. Tudo tolera campos ausentes ou de tipo errado: o formato é
do CLI e pode mudar. Nada aqui devolve conteúdo de arquivo nem saída de comando, só o resumo.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

Event = dict[str, Any]
MAX_TEXT = 200  # caracteres guardados de um alvo; o corte visual é do widget
_RAW_LIMIT = 4000  # entrada maior que isto nem é limpa por inteiro
_ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)?|.)?", re.DOTALL)

PATH_TOOLS = {"Read": "file_path", "Edit": "file_path", "Write": "file_path", "MultiEdit": "file_path",
              "NotebookEdit": "notebook_path"}
TARGET_KEYS = {"Bash": "command", "PowerShell": "command", "Grep": "pattern", "Glob": "pattern",
               "WebFetch": "url", "WebSearch": "query", "ToolSearch": "query", "Task": "description",
               "Agent": "description", "Skill": "skill", "TaskCreate": "subject"}


class StepState(Enum):
    RUNNING = "running"
    OK = "ok"
    ERROR = "error"
    STOPPED = "stopped"  # a vez acabou (Esc, morte do processo) sem o resultado chegar


@dataclass
class Step:
    """Uma chamada de ferramenta."""

    id: str
    name: str
    target: str = ""
    parent: str = ""  # id da ferramenta `Agent` quando o passo é de um subagente
    is_path: bool = False
    state: StepState = StepState.RUNNING
    detail: str = ""


@dataclass(frozen=True)
class Outcome:
    id: str
    ok: bool
    detail: str = ""
    background: bool = False  # subagente que segue trabalhando depois deste resultado


def one_line(value: object, limit: int = MAX_TEXT) -> str:
    """Texto numa linha só, sem ANSI nem caracteres de controle; "" se não for texto."""
    if not isinstance(value, str):
        return ""
    cut = len(value) > _RAW_LIMIT
    text = _ANSI.sub("", value[:_RAW_LIMIT])
    text = " ".join("".join(c if c.isspace() or unicodedata.category(c)[0] != "C" else "" for c in text).split())
    return text[: limit - 1] + "…" if len(text) > limit or (cut and len(text) == limit) else text


def relative_path(value: object, roots: Sequence[Path] = ()) -> str:
    if not isinstance(value, str):
        return ""
    for root in roots:
        path = Path(value)
        if path.is_relative_to(root):
            value = str(path.relative_to(root))
            break
    return one_line(value)


def tool_name(value: object) -> str:
    name = one_line(value, 80) or "?"
    if name.startswith("mcp__"):
        server, _, tool = name[5:].partition("__")
        return f"{server} › {tool}" if tool else server
    return name


def _todos(tool_input: Event) -> str:
    todos = tool_input.get("todos")
    items = [t for t in todos if isinstance(t, dict)] if isinstance(todos, list) else []
    if not items:
        return ""
    done = sum(t.get("status") == "completed" for t in items)
    current = next((t for t in items if t.get("status") == "in_progress"), {})
    label = one_line(current.get("activeForm")) or one_line(current.get("content"))
    return f"{done}/{len(items)}" + (f" {label}" if label else "")


def tool_target(name: object, tool_input: object, roots: Sequence[Path] = ()) -> str:
    """O alvo da ferramenta; "" para ferramenta desconhecida ou entrada malformada."""
    if not isinstance(name, str) or not isinstance(tool_input, dict):
        return ""
    if name in PATH_TOOLS:
        return relative_path(tool_input.get(PATH_TOOLS[name]), roots)
    if name == "TodoWrite":
        return _todos(tool_input)
    if name == "TaskUpdate":
        parts = (one_line(tool_input.get("taskId")), one_line(tool_input.get("status")))
        return " ".join(p for p in parts if p)
    return one_line(tool_input.get(TARGET_KEYS.get(name, "")))


def parent_id(event: Event) -> str:
    parent = event.get("parent_tool_use_id")
    return parent if isinstance(parent, str) else ""


def _blocks(event: Event) -> list[Event]:
    message = event.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def assistant_items(event: Event, roots: Sequence[Path] = ()) -> list[str | Step]:
    """Textos e ferramentas de um evento `assistant`, na ordem. Texto de subagente e thinking ficam fora."""
    if event.get("type") != "assistant":
        return []
    items: list[str | Step] = []
    parent = parent_id(event)
    for block in _blocks(event):
        kind = block.get("type")
        if kind == "text" and not event.get("parent_tool_use_id"):
            text = block.get("text")
            if isinstance(text, str) and text.strip():
                items.append(text)
        elif kind == "tool_use":
            ident, name = block.get("id"), block.get("name")
            items.append(Step(
                ident if isinstance(ident, str) else "", tool_name(name),
                tool_target(name, block.get("input"), roots), parent,
                isinstance(name, str) and name in PATH_TOOLS))
    return items


def _count(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def _result_detail(result: object) -> str:
    """Resumo sem palavras (não há o que traduzir): `L1-42`, `+3 -1`, `×12`, `HTTP 200`."""
    if not isinstance(result, dict):
        return ""
    file = result.get("file")
    if isinstance(file, dict) and _count(file.get("numLines")):
        start = _count(file.get("startLine")) or 1
        return f"L{start}-{start + file['numLines'] - 1}"
    patch = result.get("structuredPatch")
    if isinstance(patch, list) and patch:
        lines = [line for hunk in patch if isinstance(hunk, dict) and isinstance(hunk.get("lines"), list)
                 for line in hunk["lines"] if isinstance(line, str)]
        return f"+{sum(x.startswith('+') for x in lines)} -{sum(x.startswith('-') for x in lines)}"
    if isinstance(result.get("filenames"), list):  # Grep/Glob
        found = _count(result.get("numLines")) or _count(result.get("numFiles"))
        return f"×{found}" if found else ""
    if _count(result.get("code")) and "url" in result:
        return f"HTTP {result['code']}"
    return ""


def _error_detail(content: object) -> str:
    if isinstance(content, list):
        content = next((b.get("text") for b in content if isinstance(b, dict) and b.get("type") == "text"), "")
    if not isinstance(content, str):
        return ""
    text = re.sub(r"</?tool_use_error>", "", content[:_RAW_LIMIT])
    lines = [line for line in map(one_line, text.splitlines()) if line]
    # "Exit code 2" sozinho não explica: junta a primeira linha do erro.
    return one_line(": ".join(lines[:2] if lines and lines[0].startswith("Exit code") else lines[:1]), 120)


def tool_outcomes(event: Event) -> list[Outcome]:
    """Ferramentas que terminaram num evento `user` (resultados)."""
    if event.get("type") != "user":
        return []
    results = [b for b in _blocks(event) if b.get("type") == "tool_result" and isinstance(b.get("tool_use_id"), str)]
    # `tool_use_result` é um por evento: com vários resultados não dá para saber de qual é.
    extra = event.get("tool_use_result") if len(results) == 1 else None
    background = isinstance(extra, dict) and (extra.get("isAsync") is True or extra.get("status") == "async_launched")
    return [
        Outcome(b["tool_use_id"], False, _error_detail(b.get("content"))) if b.get("is_error") is True
        else Outcome(b["tool_use_id"], True, _result_detail(extra), background)
        for b in results
    ]


def finished_agent(event: Event) -> str:
    """Id da ferramenta `Agent` cujo subagente terminou (aviso `task_notification`), ou ""."""
    ident = event.get("tool_use_id")
    return ident if event.get("subtype") == "task_notification" and isinstance(ident, str) else ""


def elapsed(seconds: float) -> str:
    minutes, secs = divmod(max(0, int(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{secs:02}" if hours else f"{minutes}:{secs:02}"
