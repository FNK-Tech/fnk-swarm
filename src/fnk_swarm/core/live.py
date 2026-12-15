"""Agente que fica vivo entre mensagens, conversando por stream-json (uma linha JSON por evento).

`LiveAgent` mantém o processo, escreve cada mensagem no stdin sem fechá-lo e diz de quem é cada
evento: da mensagem enviada (`Turn`) ou de uma vez que o CLI começou sozinho (`None`; por exemplo,
quando um comando em segundo plano termina).

O que foi observado no Claude Code 2.1.x e sustenta as regras de `_route`:

- a mensagem enviada com `uuid` volta em `command_lifecycle` (`queued` -> `started`) e em
  `user_message_uuids` no `init`, no primeiro `assistant` e no `result` da vez dela;
- uma vez não solicitada não traz esse uuid, e o `result` dela tem `origin`;
- mensagem enviada durante uma vez não solicitada pode ser encaixada nela: `started` chega no meio,
  e um único `result` (com `origin` *e* com o uuid) encerra as duas. `completed` chega antes dele.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any
from uuid import uuid4

from fnk_swarm.core.agents import AgentProcess

Event = dict[str, Any]


class Turn:
    """Uma mensagem enviada e a vez do agente que responde a ela."""

    def __init__(self) -> None:
        self.uuid = str(uuid4())
        self.started = False  # o agente começou a tratar esta mensagem (a conversa existe)
        self.result: Event | None = None  # None ao fim = o processo morreu antes do `result`
        self._done = asyncio.Event()

    async def wait(self) -> None:
        await self._done.wait()

    @property
    def done(self) -> bool:
        return self._done.is_set()

    def finish(self, result: Event | None = None) -> None:
        if not self.done:
            self.result = result
            self._done.set()


def assistant_text(event: Event) -> str:
    """Texto de um evento `assistant` da conversa principal (sem subagentes, thinking e ferramentas)."""
    if event.get("type") != "assistant" or event.get("parent_tool_use_id"):
        return ""
    message = event.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    texts = (b.get("text") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return "\n\n".join(text for text in texts if isinstance(text, str) and text)


def result_text(event: Event) -> str:
    """Texto final de um `result`; nas falhas sem texto, a lista `errors`."""
    result = event.get("result")
    if isinstance(result, str) and result.strip():
        return result
    errors = event.get("errors")
    return "\n".join(str(e) for e in errors) if isinstance(errors, list) else ""


class LiveAgent:
    """`on_event(evento, vez)` e `on_text(linha)` rodam no loop do asyncio, na ordem da saída."""

    def __init__(
        self, argv: Sequence[str], *, cwd: Path | None = None, env: dict[str, str] | None = None,
        on_event: Callable[[Event, Turn | None], None], on_text: Callable[[str], None],
    ) -> None:
        # stderr à parte: misturado ao stdout, um aviso poderia cair no meio de uma linha JSON.
        self._proc = AgentProcess(argv, cwd=cwd, env=env, split_stderr=True)
        self._on_event = on_event
        self._on_text = on_text
        self._turn: Turn | None = None
        self._tagged = False  # este CLI identifica as mensagens pelo uuid
        self._reader: asyncio.Task[None] | None = None
        self._muted = False

    @property
    def running(self) -> bool:
        return self._proc.running and self._reader is not None and not self._reader.done()

    @property
    def pid(self) -> int | None:
        return self._proc.pid

    @property
    def returncode(self) -> int | None:
        return self._proc.returncode

    async def start(self) -> None:
        await self._proc.start()
        self._reader = asyncio.create_task(self._read())

    async def send(self, text: str) -> Turn:
        turn = self._turn = Turn()
        if not self.running:
            turn.finish()
            return turn
        await self._proc.send(json.dumps({
            "type": "user", "uuid": turn.uuid,
            "message": {"role": "user", "content": [{"type": "text", "text": text}]},
        }))
        return turn

    def mute(self) -> None:
        """Nada mais chega aos callbacks: o que o processo disser enquanto morre não interessa."""
        self._muted = True

    async def stop(self) -> None:
        """Encerra o processo e o leitor. Pode ser chamado mais de uma vez."""
        if self._proc.running:
            # EOF antes do terminate(): no Windows, `claude.cmd` morre sem levar o filho junto.
            with contextlib.suppress(OSError, RuntimeError):
                self._proc.close_stdin_nowait()
            await self._proc.stop()
        if self._reader is not None:
            # O que sobrou no pipe ainda é lido; um neto com o pipe aberto não nos prende.
            await asyncio.wait({self._reader}, timeout=1.0)
            self._reader.cancel()

    # ---------- leitura ----------

    async def _read(self) -> None:
        errors = asyncio.create_task(self._read_errors())
        try:
            async for line in self._proc.lines(drop_long=True):
                self._handle_line(line)
            await asyncio.wait({errors}, timeout=1.0)
            await self._proc.wait()
        finally:
            errors.cancel()
            if self._turn is not None:
                self._turn.finish()

    async def _read_errors(self) -> None:
        async for line in self._proc.lines(stderr=True):
            if line.strip() and not self._muted:
                self._on_text(line)

    def _handle_line(self, line: str) -> None:
        if not line.strip() or self._muted:
            return
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            event = None
        if not isinstance(event, dict):
            self._on_text(line)
            return
        turn = self._route(event)
        self._on_event(event, turn)
        if turn is not None and event.get("type") == "result":
            turn.finish(event)

    def _route(self, event: Event) -> Turn | None:
        """A vez a que o evento pertence; None = fora de uma mensagem do usuário."""
        kind = event.get("type")
        uuids = event.get("user_message_uuids")
        ids = [*(uuids if isinstance(uuids, list) else ()), event.get("user_message_uuid")]
        if kind == "command_lifecycle":
            self._tagged = True
            if event.get("state") == "started":
                ids.append(event.get("command_uuid"))
        self._tagged = self._tagged or any(ids)
        turn = self._turn
        if turn is None or turn.done:
            return None
        if turn.uuid in ids:
            turn.started = True
        elif not self._tagged and kind in {"assistant", "user"}:
            turn.started = True  # CLI sem uuid nos eventos: só resta a ordem de chegada
        if turn.started or (kind == "result" and not self._tagged and not event.get("origin")):
            return turn
        return None
