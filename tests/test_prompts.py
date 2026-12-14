from __future__ import annotations

from fnk_swarm.core.prompts import extract_code_blocks

ORCHESTRATOR_REPLY = """\
Dividi o trabalho em duas instâncias.

Instância: auth-api
```text
Implemente o login com JWT em src/auth.
Escreva testes.
```

Instância: db-schema
```text
Crie o schema do banco ◆ 中文
```
"""


def test_two_text_blocks_become_prompt_1_and_2():
    assert extract_code_blocks(ORCHESTRATOR_REPLY) == [
        "Implemente o login com JWT em src/auth.\nEscreva testes.",
        "Crie o schema do banco ◆ 中文",
    ]


def test_language_tag_and_tildes_and_longer_fences():
    text = "```python\nprint('x')\n```\n~~~\nraw ~~~ inside\n~~~\n````md\nuse ``` here\n````"
    assert extract_code_blocks(text) == ["print('x')", "raw ~~~ inside", "use ``` here"]


def test_unclosed_block_counts_until_the_end():
    assert extract_code_blocks("intro\n```text\nparcial\nainda") == ["parcial\nainda"]


def test_no_blocks_and_empty_blocks():
    assert extract_code_blocks("só texto `inline` aqui") == []
    assert extract_code_blocks("```\n\n```") == []


def test_indented_fence_is_dedented():
    assert extract_code_blocks("  ```text\n  linha 1\n    linha 2\n  ```") == ["linha 1\n  linha 2"]


def test_windows_line_endings():
    assert extract_code_blocks("```text\r\nA\r\nB\r\n```\r\n") == ["A\nB"]
