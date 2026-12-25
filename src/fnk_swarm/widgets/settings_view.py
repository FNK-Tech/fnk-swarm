"""Aba Settings: idioma, preset de cor, cor das respostas, agente padrão, economia de tokens e Ponytail por agente, Orquestrador (início automático,
modo, envio automático e prompt). Widgets nativos do Textual (Select, Switch, Input, TextArea, Button).

Nada é aplicado até salvar (botão ou Ctrl+S): aí o app grava o config.json, troca o idioma
e o acento na hora. Enquanto edita, trocar idioma/modo atualiza o texto do prompt só se ele
ainda é o padrão do par anterior (mesma regra de `AppConfig.with_changes`). "Restaurar padrão"
preenche todos os campos com os padrões de `AppConfig()`, também só até salvar.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.message import Message
from textual.widgets import Button, Input, Label, Select, Switch, TextArea

from fnk_swarm.core.agents import first_available_agent
from fnk_swarm.core.config import (
    ORCHESTRATOR_MODES,
    PERMISSIONS,
    THEME_PRESET_NAMES,
    AppConfig,
    is_hex_color,
)
from fnk_swarm.core.i18n import LANGUAGE_LABELS, LANGUAGES, default_orchestrator_prompt, is_default_prompt
from fnk_swarm.widgets._tr import tr

FIELD_LABELS = {
    "lbl-language": "settings.language",
    "lbl-theme": "settings.theme",
    "lbl-accent": "settings.custom_accent",
    "lbl-response": "settings.response_color",
    "lbl-agent": "settings.default_agent",
    "lbl-autostart": "settings.auto_start",
    "lbl-updates": "settings.check_updates",
    "lbl-permissions": "settings.permissions",
    "lbl-light": "settings.light_context",
    "lbl-share": "settings.share_context",
    "lbl-saver": "settings.token_saver",
    "lbl-ponytail": "settings.ponytail",
    "lbl-mode": "settings.mode",
    "lbl-autosend": "settings.guided_auto_send",
    "lbl-prompt": "settings.prompt",
    "settings-hint": "settings.hint",
}


class SettingsView(VerticalScroll):
    BINDINGS = [Binding("ctrl+s", "save", "Save", show=False)]

    class Saved(Message):
        def __init__(self, config: AppConfig) -> None:
            super().__init__()
            self.config = config

    def __init__(
        self,
        config: AppConfig,
        agents: Iterable[str],
        available: Iterable[str] = (),
        *,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.config = config
        self.agents = list(dict.fromkeys(agents))
        self.available = set(available)
        # Um Switch por agente, em cada regra. Inclui binários só da config; sem id: o nome pode ser um caminho.
        names = dict.fromkeys([*self.agents, config.default_agent, *config.token_saver_agents,
                               *config.ponytail_agents])
        self.saver_switches = {n: Switch(n in config.token_saver_agents) for n in names}
        self.ponytail_switches = {n: Switch(n in config.ponytail_agents) for n in names}
        self._saver_labels = {n: Label(classes="switch-label") for n in names}
        self._ponytail_labels = {n: Label(classes="switch-label") for n in names}
        # Par (idioma, modo) cujo padrão está/estava no TextArea, para a sincronização.
        self._prompt_lang = config.language
        self._prompt_mode = config.orchestrator_mode

    def compose(self) -> ComposeResult:
        c = self.config
        yield Label(id="settings-title", classes="dialog-title")
        yield Label(id="lbl-language", classes="field-label")
        yield Select([(LANGUAGE_LABELS[code], code) for code in LANGUAGES], value=c.language,
                     allow_blank=False, id="set-language")
        yield Label(id="lbl-theme", classes="field-label")
        yield Select(self._theme_options(), value=c.theme_preset, allow_blank=False, id="set-theme")
        yield Label(id="lbl-accent", classes="field-label")
        yield Input(c.custom_accent, id="set-accent", max_length=7)
        yield Label(id="lbl-response", classes="field-label")
        yield Input(c.response_color, id="set-response", max_length=7)
        yield Label(id="lbl-agent", classes="field-label")
        yield Select(self._agent_options(c.default_agent), value=c.default_agent, allow_blank=False,
                     id="set-agent")
        yield Label(id="lbl-permissions", classes="field-label")
        yield Select(self._permission_options(), value=c.permissions, allow_blank=False, id="set-permissions")
        with Horizontal(classes="switch-row"):
            yield Switch(c.light_context, id="set-light")
            yield Label(id="lbl-light", classes="switch-label")
        with Horizontal(classes="switch-row"):
            yield Switch(c.share_context, id="set-share")
            yield Label(id="lbl-share", classes="switch-label")
        with Horizontal(classes="switch-row"):
            yield Switch(c.auto_start_orchestrator, id="set-autostart")
            yield Label(id="lbl-autostart", classes="switch-label")
        with Horizontal(classes="switch-row"):
            yield Switch(c.check_updates, id="set-updates")
            yield Label(id="lbl-updates", classes="switch-label")
        yield Label(id="lbl-saver", classes="field-label")
        for name, switch in self.saver_switches.items():
            with Horizontal(classes="switch-row -saver"):
                yield switch
                yield self._saver_labels[name]
        yield Label(id="lbl-ponytail", classes="field-label")
        for name, switch in self.ponytail_switches.items():
            with Horizontal(classes="switch-row -saver"):
                yield switch
                yield self._ponytail_labels[name]
        yield Label(id="lbl-mode", classes="field-label")
        yield Select(self._mode_options(), value=c.orchestrator_mode, allow_blank=False, id="set-mode")
        with Horizontal(classes="switch-row"):
            yield Switch(c.guided_auto_send, id="set-autosend")
            yield Label(id="lbl-autosend", classes="switch-label")
        yield Label(id="lbl-prompt", classes="field-label")
        yield TextArea(c.orchestrator_prompt, id="set-prompt", soft_wrap=True, tab_behavior="focus")
        with Horizontal(classes="settings-buttons"):
            yield Button(id="btn-restore")
            yield Button(id="btn-save", variant="primary")
        yield Label(id="settings-hint", classes="dialog-hint")

    def on_mount(self) -> None:
        self.relabel()

    # ---------- opções traduzidas ----------

    def _theme_options(self) -> list[tuple[str, str]]:
        return [(tr(self, f"theme.{name}"), name) for name in THEME_PRESET_NAMES]

    def _permission_options(self) -> list[tuple[str, str]]:
        return [(tr(self, f"settings.permissions_{name}"), name) for name in PERMISSIONS]

    def _mode_options(self) -> list[tuple[str, str]]:
        return [(tr(self, f"settings.mode_{mode}"), mode) for mode in ORCHESTRATOR_MODES]

    def _agent_options(self, current: str) -> list[tuple[str, str]]:
        names = list(dict.fromkeys([*self.agents, current]))
        return [(self._agent_label(name), name) for name in names]

    def _agent_label(self, name: str) -> str:
        return name if name in self.available else f"{name} ({tr(self, 'settings.not_found')})"

    def relabel(self) -> None:
        self.query_one("#settings-title", Label).update(tr(self, "settings.title"))
        for widget_id, key in FIELD_LABELS.items():
            self.query_one(f"#{widget_id}", Label).update(tr(self, key))
        for labels in (self._saver_labels, self._ponytail_labels):
            for name, label in labels.items():
                label.update(Text(self._agent_label(name)))
        self.query_one("#btn-restore", Button).label = tr(self, "settings.restore")
        self.query_one("#btn-save", Button).label = tr(self, "settings.save")
        for select_id, options in (
            ("#set-theme", self._theme_options()),
            ("#set-mode", self._mode_options()),
            ("#set-permissions", self._permission_options()),
            ("#set-agent", self._agent_options(str(self.query_one("#set-agent", Select).value))),
        ):
            select = self.query_one(select_id, Select)
            value = select.value
            with select.prevent(Select.Changed):
                select.set_options(options)
                select.value = value

    # ---------- edição ----------

    def load(self, config: AppConfig) -> None:
        """Mostra `config` nos campos, sem aplicar: `self.config` segue sendo a última salva."""
        self._prompt_lang = config.language
        self._prompt_mode = config.orchestrator_mode
        for select_id, value in (("#set-language", config.language), ("#set-theme", config.theme_preset),
                                 ("#set-mode", config.orchestrator_mode),
                                 ("#set-permissions", config.permissions)):
            select = self.query_one(select_id, Select)
            with select.prevent(Select.Changed):
                select.value = value
        agent = self.query_one("#set-agent", Select)
        with agent.prevent(Select.Changed):
            agent.set_options(self._agent_options(config.default_agent))
            agent.value = config.default_agent
        self.query_one("#set-accent", Input).value = config.custom_accent
        self.query_one("#set-response", Input).value = config.response_color
        self.query_one("#set-autostart", Switch).value = config.auto_start_orchestrator
        self.query_one("#set-updates", Switch).value = config.check_updates
        self.query_one("#set-share", Switch).value = config.share_context
        self.query_one("#set-light", Switch).value = config.light_context
        for name, switch in self.saver_switches.items():
            switch.value = name in config.token_saver_agents
        for name, switch in self.ponytail_switches.items():
            switch.value = name in config.ponytail_agents
        self.query_one("#set-autosend", Switch).value = config.guided_auto_send
        self.query_one("#set-prompt", TextArea).text = config.orchestrator_prompt
        self.relabel()

    @property
    def prompt_area(self) -> TextArea:
        return self.query_one("#set-prompt", TextArea)

    @on(Select.Changed, "#set-language, #set-mode")
    def _sync_prompt(self, event: Select.Changed) -> None:
        lang = str(self.query_one("#set-language", Select).value)
        mode = str(self.query_one("#set-mode", Select).value)
        if (lang, mode) == (self._prompt_lang, self._prompt_mode):
            return
        if is_default_prompt(self.prompt_area.text, self._prompt_lang, self._prompt_mode):
            self.prompt_area.text = default_orchestrator_prompt(lang, mode)
        self._prompt_lang, self._prompt_mode = lang, mode

    @on(Button.Pressed, "#btn-restore")
    def _restore(self, event: Button.Pressed) -> None:
        event.stop()
        defaults = AppConfig()
        # Mesma regra do zero-config: não escolher um CLI que não está instalado.
        self.load(replace(defaults, default_agent=first_available_agent() or defaults.default_agent))

    @on(Button.Pressed, "#btn-save")
    def _save_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.action_save()

    def collect(self) -> AppConfig | None:
        """Config dos campos; None (com aviso) se uma cor for inválida."""
        accent = self.query_one("#set-accent", Input).value.strip()
        preset = str(self.query_one("#set-theme", Select).value)
        if not is_hex_color(accent):
            if preset == "custom":
                self.notify(tr(self, "notify.invalid_accent"), severity="error")
                return None
            accent = self.config.custom_accent
        response = self.query_one("#set-response", Input).value.strip()
        if not is_hex_color(response):
            self.notify(tr(self, "notify.invalid_response_color"), severity="error")
            return None
        return AppConfig.from_dict({
            **self.config.to_dict(),  # o que não tem campo aqui fica como está
            "language": self.query_one("#set-language", Select).value,
            "theme_preset": preset,
            "custom_accent": accent,
            "response_color": response,
            "default_agent": self.query_one("#set-agent", Select).value,
            "auto_start_orchestrator": self.query_one("#set-autostart", Switch).value,
            "check_updates": self.query_one("#set-updates", Switch).value,
            "share_context": self.query_one("#set-share", Switch).value,
            "light_context": self.query_one("#set-light", Switch).value,
            "permissions": self.query_one("#set-permissions", Select).value,
            "token_saver_agents": [name for name, switch in self.saver_switches.items() if switch.value],
            "ponytail_agents": [name for name, switch in self.ponytail_switches.items() if switch.value],
            "orchestrator_mode": self.query_one("#set-mode", Select).value,
            "guided_auto_send": self.query_one("#set-autosend", Switch).value,
            "orchestrator_prompt": self.prompt_area.text,
        })

    def action_save(self) -> None:
        config = self.collect()
        if config is not None:
            self.config = config
            self.post_message(self.Saved(config))

    def focus_first(self) -> None:
        self.query_one("#set-language", Select).focus()
