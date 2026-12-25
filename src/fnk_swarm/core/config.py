"""Configuração do FNK Swarm.

Duas fontes, separadas de propósito:
- `Settings`: ambiente (`.env` opcional) -> diretórios de dados/config e chaves de API.
  Chaves NUNCA vão para o config.json.
- `AppConfig`: preferências do usuário em `user_config_dir("fnk-swarm")/config.json`
  (UTF-8), editadas pela aba Settings.

Sincronização do prompt do Orquestrador: ao trocar `language` ou `orchestrator_mode`,
se o prompt atual ainda é o texto padrão do par (idioma, modo) anterior, ele passa para o
padrão do novo par; um prompt escrito pelo usuário é preservado.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Literal, get_args

from fnk_swarm.core.i18n import (
    DEFAULT_LANGUAGE,
    LANGUAGES,
    Language,
    OrchestratorMode,
    default_orchestrator_prompt,
    is_default_prompt,
)
from fnk_swarm.core.paths import (
    UnsafeDataDirError,
    config_file,
    ensure_data_dir,
    resolve_config_dir,
    resolve_data_dir,
)

ThemePreset = Literal["fnk-orange", "terminal-green", "arctic-white", "custom"]
THEME_PRESET_NAMES: tuple[ThemePreset, ...] = get_args(ThemePreset)
Permissions = Literal["auto", "edits", "agent"]
PERMISSIONS: tuple[Permissions, ...] = get_args(Permissions)
ORCHESTRATOR_MODES: tuple[OrchestratorMode, ...] = get_args(OrchestratorMode)

# Cor de acento de cada preset (o preset "custom" usa `custom_accent`).
THEME_PRESETS: dict[str, str] = {
    "fnk-orange": "#FF9900",
    "terminal-green": "#00E58A",
    "arctic-white": "#FFFFFF",
}
DEFAULT_ACCENT = THEME_PRESETS["fnk-orange"]
# Laranja claro: se distingue do pedido (branco), dos passos (cinza) e dos destaques (acento).
DEFAULT_RESPONSE_COLOR = "#FFCC80"
DEFAULT_AGENT = "claude"

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


class ConfigError(Exception):
    """Configuração inválida; a mensagem é segura para exibir (nunca contém segredos)."""


def is_hex_color(value: object) -> bool:
    return isinstance(value, str) and bool(_HEX.match(value))


def _agent_names(value: object) -> tuple[str, ...]:
    """Nomes sem repetição, na ordem; qualquer valor inválido -> () (padrão do campo)."""
    if not isinstance(value, (list, tuple)) or not all(isinstance(v, str) and v.strip() for v in value):
        return ()
    return tuple(dict.fromkeys(v.strip() for v in value))


# ---------------------------------------------------------------- ambiente


@dataclass(frozen=True)
class Settings:
    data_dir: Path | None = None
    config_dir: Path | None = None

    @staticmethod
    def api_key(env_name: str) -> str | None:
        """Lê uma chave de API do ambiente. Nunca logar nem persistir o valor."""
        value = os.environ.get(env_name, "").strip()
        return value or None

    @property
    def config_path(self) -> Path | None:
        return config_file(self.config_dir) if self.config_dir else None


def _load_env(folder: Path) -> None:
    """`<folder>/.env`, sem sobrescrever o ambiente. Sem o arquivo, nem importa o dotenv: os comandos
    `fnk-swarm` rodam a cada passo do Orquestrador."""
    path = folder / ".env"
    if os.path.exists(path):  # não `is_file()`: pode ser um FIFO, que o dotenv lê (é como o 1Password o entrega)
        from dotenv import load_dotenv

        load_dotenv(path, override=False, encoding="utf-8")  # encoding explícito: Windows = cp1252


def load_settings(cwd: Path | None = None) -> Settings:
    """Ambiente: `<cwd>/.env` (projeto de onde `fnk-swarm` foi chamado) e, como fallback,
    `<user_config_dir>/.env`. Nenhum dos dois sobrescreve variáveis já exportadas no shell."""
    cwd = cwd or Path.cwd()
    _load_env(cwd)
    try:
        config_dir = resolve_config_dir(os.environ.get("FNK_SWARM_CONFIG_DIR") or None)
        _load_env(config_dir)
        return Settings(
            data_dir=resolve_data_dir(os.environ.get("FNK_SWARM_DATA_DIR") or None),
            config_dir=config_dir,
        )
    except UnsafeDataDirError as exc:
        raise ConfigError(str(exc)) from exc


# --------------------------------------------------------------- config.json


@dataclass(frozen=True)
class AppConfig:
    language: Language = DEFAULT_LANGUAGE
    theme_preset: ThemePreset = "fnk-orange"
    custom_accent: str = DEFAULT_ACCENT
    response_color: str = DEFAULT_RESPONSE_COLOR  # texto das respostas dos agentes
    default_agent: str = DEFAULT_AGENT
    auto_start_orchestrator: bool = True
    check_updates: bool = True
    # Sessões do Claude partem de um contexto inicial comum, pago uma vez (`core/shared.py`).
    share_context: bool = True
    # Sessões do Claude só com as ferramentas essenciais, sem MCP nem skills; o Orquestrador, também sem as
    # instruções do projeto (recebe um resumo). Uma instância pode pedir tudo (`fnk-swarm new --full`).
    light_context: bool = True
    # O que as instâncias fazem sem perguntar. `auto`: o agente revisa cada ação, ou o modo que o usuário já
    # escolheu no CLI; `edits`: só editar arquivos na pasta delas; `agent`: nada além do configurado no CLI.
    permissions: Permissions = "auto"
    token_saver_agents: tuple[str, ...] = ()  # agentes que recebem a regra de economia; vazio = desligado
    ponytail_agents: tuple[str, ...] = ()  # agentes cujas instâncias recebem a regra do Ponytail
    orchestrator_mode: OrchestratorMode = "guided"
    guided_auto_send: bool = False  # modo guiado: os blocos ```send da resposta vão para as instâncias
    orchestrator_prompt: str = field(default="")

    def __post_init__(self) -> None:
        # Vazio ou igual a um padrão de versão anterior -> padrão atual do (idioma, modo).
        prompt = self.orchestrator_prompt
        if not prompt.strip() or (
            prompt.strip() != self.default_prompt.strip()
            and is_default_prompt(prompt, self.language, self.orchestrator_mode)
        ):
            object.__setattr__(self, "orchestrator_prompt", self.default_prompt)

    @property
    def default_prompt(self) -> str:
        return default_orchestrator_prompt(self.language, self.orchestrator_mode)

    @property
    def sends_automatically(self) -> bool:
        """O envio automático só existe no modo guiado."""
        return self.guided_auto_send and self.orchestrator_mode == "guided"

    @property
    def accent(self) -> str:
        if self.theme_preset == "custom":
            return self.custom_accent.upper()
        return THEME_PRESETS[self.theme_preset]

    def with_changes(self, **changes: Any) -> AppConfig:
        """Cópia validada com `changes`, aplicando a sincronização do prompt."""
        data = {**asdict(self), **changes}
        lang_or_mode_changed = (
            data["language"] != self.language or data["orchestrator_mode"] != self.orchestrator_mode
        )
        if lang_or_mode_changed and "orchestrator_prompt" not in changes:
            if is_default_prompt(self.orchestrator_prompt, self.language, self.orchestrator_mode):
                data["orchestrator_prompt"] = default_orchestrator_prompt(
                    data["language"], data["orchestrator_mode"]
                )
        return AppConfig.from_dict(data)

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "token_saver_agents": list(self.token_saver_agents),  # como no JSON
                "ponytail_agents": list(self.ponytail_agents)}

    @classmethod
    def from_dict(cls, raw: object) -> AppConfig:
        """Lê um dict vindo do JSON; campos inválidos ou ausentes voltam ao padrão."""
        if not isinstance(raw, dict):
            return cls()
        d = cls()
        language = raw.get("language")
        preset = raw.get("theme_preset")
        accent = raw.get("custom_accent")
        response = raw.get("response_color")
        agent = raw.get("default_agent")
        auto = raw.get("auto_start_orchestrator")
        updates = raw.get("check_updates")
        share, light = raw.get("share_context"), raw.get("light_context")
        permissions = raw.get("permissions")
        mode = raw.get("orchestrator_mode")
        auto_send = raw.get("guided_auto_send")
        prompt = raw.get("orchestrator_prompt")
        return cls(
            language=language if language in LANGUAGES else d.language,
            theme_preset=preset if preset in THEME_PRESET_NAMES else d.theme_preset,
            custom_accent=accent.upper() if is_hex_color(accent) else d.custom_accent,
            response_color=response.upper() if is_hex_color(response) else d.response_color,
            default_agent=agent.strip() if isinstance(agent, str) and agent.strip() else d.default_agent,
            auto_start_orchestrator=auto if isinstance(auto, bool) else d.auto_start_orchestrator,
            check_updates=updates if isinstance(updates, bool) else d.check_updates,
            share_context=share if isinstance(share, bool) else d.share_context,
            light_context=light if isinstance(light, bool) else d.light_context,
            permissions=permissions if permissions in PERMISSIONS else d.permissions,
            token_saver_agents=_agent_names(raw.get("token_saver_agents")),
            ponytail_agents=_agent_names(raw.get("ponytail_agents")),
            orchestrator_mode=mode if mode in ORCHESTRATOR_MODES else d.orchestrator_mode,
            guided_auto_send=auto_send if isinstance(auto_send, bool) else d.guided_auto_send,
            orchestrator_prompt=prompt if isinstance(prompt, str) else "",
        )


def load_config(path: Path | None) -> AppConfig:
    """Config salva em `path`; padrão se não existir ou estiver corrompida."""
    if path is None or not path.is_file():
        return AppConfig()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return AppConfig()
    return AppConfig.from_dict(raw)


def save_config(config: AppConfig, path: Path) -> None:
    """Grava em UTF-8 de forma atômica (arquivo temporário + replace, vale no Windows)."""
    ensure_data_dir(path.parent)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(config.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
