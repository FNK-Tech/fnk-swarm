"""Texto trocado com o agente: regras (Orquestrador, economia de tokens) + pedido, e blocos de código da resposta.

Cada bloco ```...``` vira um botão `[ Prompt N ]` abaixo da resposta e pode ser copiado com `1`..`9`.
Aceita cercas de crases ou tis com 3+ caracteres; o fechamento precisa usar o mesmo
caractere e ter pelo menos o mesmo tamanho (como no CommonMark). Bloco sem fechamento
(resposta interrompida) também conta, até o fim do texto.
"""

from __future__ import annotations

import re

_FENCE = re.compile(r"^(?P<indent> {0,3})(?P<fence>`{3,}|~{3,})(?P<info>[^`]*)$")


def with_rule(rule: str, request: str, saver: str = "") -> str:
    """Regra do Orquestrador, regra de economia e pedido numa só mensagem, separados por tags.

    Regra vazia não entra; sem nenhuma, a mensagem é o pedido, sem tags.
    """
    rules = [f"<{tag}>\n{text.strip()}\n</{tag}>\n\n"
             for tag, text in (("orchestrator_rules", rule), ("token_saving_rules", saver)) if text.strip()]
    return "".join(rules) + f"<user_request>\n{request}\n</user_request>" if rules else request


def extract_code_blocks(text: str) -> list[str]:
    """Conteúdo bruto de cada bloco cercado, na ordem, sem as cercas nem a linha de info."""
    blocks: list[str] = []
    current: list[str] | None = None
    fence = ""
    indent = 0
    for line in text.splitlines():
        if current is None:
            match = _FENCE.match(line)
            if match:
                fence = match.group("fence")
                indent = len(match.group("indent"))
                current = []
            continue
        stripped = line.strip()
        if stripped and set(stripped) == {fence[0]} and len(stripped) >= len(fence):
            blocks.append("\n".join(current))
            current = None
            continue
        # Remove a indentação da cerca de abertura (até `indent` espaços), como no CommonMark.
        current.append(line[min(indent, len(line) - len(line.lstrip(" "))):])
    if current is not None:
        blocks.append("\n".join(current))
    return [block.strip("\n") for block in blocks if block.strip()]
