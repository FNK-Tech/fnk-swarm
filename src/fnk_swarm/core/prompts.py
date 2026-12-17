"""Texto trocado com o agente: regras (Orquestrador, economia de tokens) + pedido, e blocos de código da resposta.

Cada bloco ```...``` vira um botão `[ Prompt N ]` abaixo da resposta e pode ser copiado com `1`..`9`.
Aceita cercas de crases ou tis com 3+ caracteres; o fechamento precisa usar o mesmo
caractere e ter pelo menos o mesmo tamanho (como no CommonMark). Bloco sem fechamento
(resposta interrompida) também conta, até o fim do texto.

Envio automático do modo guiado: um bloco ```send 2 ou ```send new [nome] é uma mensagem para uma
instância (`extract_sends`). Só vale fechado; os outros blocos nunca são enviados.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

_FENCE = re.compile(r"^(?P<indent> {0,3})(?P<fence>`{3,}|~{3,})(?P<info>[^`]*)$")


def with_rule(rule: str, request: str, saver: str = "", ponytail: str = "") -> str:
    """Regra do Orquestrador, regras de economia e do Ponytail e pedido numa só mensagem, separados por tags.

    Regra vazia não entra; sem nenhuma, a mensagem é o pedido, sem tags.
    """
    rules = [f"<{tag}>\n{text.strip()}\n</{tag}>\n\n"
             for tag, text in (("orchestrator_rules", rule), ("token_saving_rules", saver),
                               ("ponytail_rules", ponytail)) if text.strip()]
    return "".join(rules) + f"<user_request>\n{request}\n</user_request>" if rules else request


@dataclass(frozen=True)
class CodeBlock:
    info: str  # o que vem depois da cerca de abertura (`text`, `send 2`...)
    text: str
    closed: bool
    # Uma linha do texto parece abrir outro bloco com a mesma cerca: o fechamento pode ser o de dentro.
    ambiguous: bool


@dataclass(frozen=True)
class SendBlock:
    """Mensagem para uma instância. `target`: "new" ou o que foi escrito no lugar do número."""

    target: str
    name: str | None  # só com `new`
    text: str
    ambiguous: bool = False

    @property
    def number(self) -> int | None:
        return int(self.target) if re.fullmatch(r"[0-9]{1,6}", self.target) else None


def _code_blocks(text: str) -> Iterator[CodeBlock]:
    """Cada bloco cercado, na ordem, inclusive os vazios e o que ficou sem fechamento."""
    current: list[str] | None = None
    fence = info = ""
    indent = 0
    ambiguous = False
    for line in text.splitlines():
        match = _FENCE.match(line)
        if current is None:
            if match:
                fence, info = match.group("fence"), match.group("info").strip()
                indent = len(match.group("indent"))
                current, ambiguous = [], False
            continue
        stripped = line.strip()
        if stripped and set(stripped) == {fence[0]} and len(stripped) >= len(fence):
            yield CodeBlock(info, "\n".join(current).strip("\n"), True, ambiguous)
            current = None
            continue
        if match and match.group("fence")[0] == fence[0] and len(match.group("fence")) >= len(fence):
            ambiguous = True
        # Remove a indentação da cerca de abertura (até `indent` espaços), como no CommonMark.
        current.append(line[min(indent, len(line) - len(line.lstrip(" "))):])
    if current is not None:
        yield CodeBlock(info, "\n".join(current).strip("\n"), False, ambiguous)


def extract_code_blocks(text: str) -> list[str]:
    """Conteúdo bruto de cada bloco cercado, na ordem, sem as cercas nem a linha de info."""
    return [block.text for block in _code_blocks(text) if block.text.strip()]


def extract_sends(text: str) -> list[SendBlock]:
    """Blocos `send` fechados, na ordem. Destino inválido e texto vazio vêm também, para virar aviso."""
    sends = []
    for block in _code_blocks(text):
        word, _, rest = block.info.partition(" ")
        if word != "send" or not block.closed:
            continue
        target = " ".join(rest.split())
        name = None
        if target.split(" ")[0] == "new":
            target, _, name = target.partition(" ")
        sends.append(SendBlock(target, name or None, block.text.strip(), block.ambiguous))
    return sends
