"""Diálogos modais traduzidos: ajuda (?), novo agente com prompt (N), nome (n, r), confirmação (d)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from rich.cells import cell_len
from textual import events, on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.screen import ModalScreen
from textual.widgets import Input, Label, Select, Static

from fnk_swarm.widgets._tr import tr
from fnk_swarm.widgets.prompt_area import PromptArea
from fnk_swarm.widgets.status_bar import format_key

KEY_COLUMN = 10
SHORT_HEIGHT = 20  # abaixo disso o diálogo perde o respiro vertical para caber inteiro


class AgentDialog(ModalScreen):
    """Base dos modais que criam instância: seletores de uma linha, já no padrão, para o agente e
    para onde ele trabalha (worktree próprio ou pasta atual).

    `agents` são pares (rótulo, nome do CLI). `Tab` chega aos seletores, `Enter`/setas abrem a
    lista e escolher devolve o foco ao campo `return_focus`, onde `Enter` confirma.
    """

    BINDINGS = [Binding("escape", "cancel", "Cancel", show=False)]
    return_focus = ""

    def __init__(self, agents: Sequence[tuple[str, str]], agent: str,
                 models: Mapping[str, Sequence[str]] | None = None, light: bool = True) -> None:
        """`models`: modelos de cada agente que aceita escolher modelo e contexto leve; `light`: o inicial."""
        super().__init__()
        self.models = models or {}
        self.model = ""  # "" = padrão do CLI
        self.light = light
        self.agents = list(agents)
        self.agent = agent
        self.worktree = True

    def agent_row(self) -> ComposeResult:
        with Horizontal(classes="agent-row"):
            yield Label(tr(self, "dialog.agent"), classes="agent-label")
            yield Select(self.agents, value=self.agent, allow_blank=False, compact=True, id="agent-select")
        with Horizontal(classes="agent-row -next"):
            yield Label(tr(self, "dialog.workspace"), classes="agent-label")
            yield Select([(tr(self, "dialog.worktree"), True), (tr(self, "dialog.current_folder"), False)],
                         value=True, allow_blank=False, compact=True, id="workspace-select")
        if not self.models:
            return
        with Horizontal(classes="agent-row -next -profile"):
            yield Label(tr(self, "dialog.model"), classes="agent-label")
            yield Select(self._model_options(), value="", allow_blank=False, compact=True, id="model-select")
        with Horizontal(classes="agent-row -next -profile"):
            yield Label(tr(self, "dialog.context"), classes="agent-label")
            yield Select([(tr(self, "dialog.context_light"), True), (tr(self, "dialog.context_full"), False)],
                         value=self.light, allow_blank=False, compact=True, id="context-select")

    def _model_options(self) -> list[tuple[str, str]]:
        return [(tr(self, "dialog.model_default"), ""), *((m, m) for m in self.models.get(self.agent, ()))]

    def _show_profile(self) -> None:
        for row in self.query(".-profile"):
            row.display = self.agent in self.models

    @property
    def profile(self) -> tuple[str | None, bool]:
        """(modelo, contexto leve) para `add_session`."""
        return self.model or None, self.light

    def on_resize(self, event: events.Resize) -> None:
        self.query_one(".dialog").set_class(event.size.height < SHORT_HEIGHT, "-short")

    @on(Select.Changed, "#agent-select")
    def _agent_chosen(self, event: Select.Changed) -> None:
        event.stop()
        if event.value == self.agent:
            return  # aviso do valor inicial, na montagem
        self.agent, self.model = str(event.value), ""
        for select in self.query("#model-select").results(Select):
            with select.prevent(Select.Changed):
                select.set_options(self._model_options())
                select.value = ""
        self._show_profile()
        self.query_one(self.return_focus).focus()

    @on(Select.Changed, "#model-select")
    def _model_chosen(self, event: Select.Changed) -> None:
        event.stop()
        if event.value != self.model:
            self.model = str(event.value)
            self.query_one(self.return_focus).focus()

    @on(Select.Changed, "#context-select")
    def _context_chosen(self, event: Select.Changed) -> None:
        event.stop()
        if event.value != self.light:
            self.light = bool(event.value)
            self.query_one(self.return_focus).focus()

    @on(Select.Changed, "#workspace-select")
    def _workspace_chosen(self, event: Select.Changed) -> None:
        event.stop()
        if event.value == self.worktree:
            return
        self.worktree = bool(event.value)
        self.query_one(self.return_focus).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)


class HelpScreen(ModalScreen[None]):
    BINDINGS = [
        Binding("escape,q,question_mark,enter", "dismiss", "Close", show=False),
    ]

    def __init__(self, bindings: Iterable[Binding]) -> None:
        super().__init__()
        # A descrição da Binding é a chave i18n (ex.: "help.new_agent").
        self._shortcuts = [b for b in bindings if b.description]

    def compose(self) -> ComposeResult:
        rows = []
        for b in self._shortcuts:
            key = format_key(b.key_display or b.key)
            rows.append(Content.from_markup(
                "[b $primary]$key[/]  [$text-soft]$desc[/]",
                key=key + " " * max(0, KEY_COLUMN - cell_len(key)),
                desc=tr(self, b.description),
            ))
        with Vertical(classes="dialog"):
            yield Label(tr(self, "help.title"), classes="dialog-title")
            yield Static(Content("\n").join(rows), id="help-body")
            yield Label(tr(self, "help.close"), classes="dialog-hint")


class PromptScreen(AgentDialog):
    """Novo agente com prompt (N): nome (opcional), prompt inicial e agente.

    `Tab` alterna os campos; `Enter` no nome vai para o prompt, no prompt cria o agente.
    Nome vazio vira o sugerido (`instance N`). Devolve (nome, prompt, agente, worktree, modelo, contexto
    leve) ou None.
    """

    return_focus = "#initial-prompt"

    def __init__(self, suggested: str, agents: Sequence[tuple[str, str]], agent: str,
                 models: Mapping[str, Sequence[str]] | None = None, light: bool = True) -> None:
        super().__init__(agents, agent, models, light)
        self.suggested = suggested

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label(tr(self, "prompt.title"), classes="dialog-title")
            yield Input(placeholder=tr(self, "prompt.name_placeholder", name=self.suggested),
                        id="agent-name", max_length=64)
            yield PromptArea(tr(self, "prompt.placeholder"), id="initial-prompt")
            yield from self.agent_row()
            yield Label(tr(self, "prompt.hint"), classes="dialog-hint")

    def on_mount(self) -> None:
        self._show_profile()
        self.query_one("#agent-name", Input).focus()

    def on_resize(self, event: events.Resize) -> None:
        super().on_resize(event)
        # O que sobra dos 90% da tela depois das outras linhas do diálogo (ver `.dialog` no TCSS).
        others = (9 if event.size.height < SHORT_HEIGHT else 14) + 2 * (self.agent in self.models)
        self.query_one(PromptArea).styles.max_height = max(3, event.size.height * 9 // 10 - others)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.query_one(PromptArea).focus()

    def on_prompt_area_submitted(self, event: PromptArea.Submitted) -> None:
        event.stop()
        if not event.value.strip():
            return  # prompt obrigatório: Enter vazio não fecha
        name = " ".join(self.query_one("#agent-name", Input).value.split()) or self.suggested
        self.dismiss((name, event.value, self.agent, self.worktree, *self.profile))


class ConfirmScreen(ModalScreen[bool]):
    """Confirmação simples: `Enter`/`y` confirmam, `Esc`/`n` cancelam."""

    BINDINGS = [
        Binding("enter,y", "answer(True)", "Yes", show=False),
        Binding("escape,n", "answer(False)", "No", show=False),
    ]

    def __init__(self, title: str) -> None:
        super().__init__()
        self.title_text = title

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog -compact"):
            yield Label(self.title_text, classes="dialog-title")
            yield Label(tr(self, "delete.hint"), classes="dialog-hint")

    def action_answer(self, value: bool) -> None:
        self.dismiss(value)


class NameScreen(AgentDialog):
    """Modal compacto para nomear (n / Ctrl+N) ou renomear (r) uma instância.

    Vem pré-preenchido e com o texto todo selecionado: `Enter` aceita o nome sugerido,
    digitar substitui. Nome vazio volta ao sugerido. Devolve (nome, agente, worktree, modelo, contexto
    leve) ou None (`Esc`). Sem `agents` é o modo renomear: não mostra os seletores.
    """

    return_focus = "#instance-name"

    def __init__(self, value: str, agents: Sequence[tuple[str, str]] = (), agent: str = "",
                 models: Mapping[str, Sequence[str]] | None = None, light: bool = True) -> None:
        super().__init__(agents, agent, models, light)
        self.value = value

    def compose(self) -> ComposeResult:
        title = "name.new_title" if self.agents else "name.rename_title"
        with Vertical(classes="dialog -compact"):
            yield Label(tr(self, title), classes="dialog-title")
            yield Input(self.value, placeholder=tr(self, "name.placeholder"), id="instance-name",
                        max_length=64, select_on_focus=True)
            if self.agents:
                yield from self.agent_row()
            yield Label(tr(self, "name.new_hint" if self.agents else "name.hint"), classes="dialog-hint")

    def on_mount(self) -> None:
        self._show_profile()
        self.query_one(Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.dismiss((" ".join(event.value.split()) or self.value, self.agent, self.worktree, *self.profile))
