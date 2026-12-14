from __future__ import annotations

import re
import string

import pytest
from rich.cells import cell_len

from fnk_swarm.core.i18n import (
    KEYS,
    LANGUAGE_LABELS,
    LANGUAGES,
    STRINGS,
    default_orchestrator_prompt,
    is_default_prompt,
    t,
)

_FIELDS = string.Formatter()


def placeholders(text: str) -> set[str]:
    return {name for _, name, _, _ in _FIELDS.parse(text) if name}


def test_nine_languages_in_order_with_native_labels():
    assert LANGUAGES == ("en", "pt", "es", "fr", "de", "ru", "zh", "ja", "ko")
    assert [LANGUAGE_LABELS[c] for c in LANGUAGES] == ["EN", "PT", "ES", "FR", "DE", "RU", "中文", "日本語", "한국어"]
    assert set(STRINGS) == set(LANGUAGES)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_every_key_exists_and_is_not_empty(lang):
    table = STRINGS[lang]
    assert set(table) == KEYS, sorted(set(KEYS) ^ set(table))
    empty = [k for k, v in table.items() if not isinstance(v, str) or not v.strip()]
    assert not empty


@pytest.mark.parametrize("lang", LANGUAGES)
def test_placeholders_match_english(lang):
    for key in KEYS:
        assert placeholders(STRINGS[lang][key]) == placeholders(STRINGS["en"][key]), (lang, key)


def test_required_ui_areas_are_covered():
    prefixes = {k.split(".")[0] for k in KEYS}
    assert {"banner", "tab", "sidebar", "status", "footer", "help", "settings", "orchestrator"} <= prefixes
    assert {"tab.terminal", "tab.diff", "tab.settings", "orchestrator.guided", "orchestrator.autonomous"} <= KEYS


def test_portuguese_orchestrator_prompts_match_spec():
    assert default_orchestrator_prompt("pt", "guided").startswith(
        "Olá, você é o orquestrador desta sessão no FNK Swarm. Analise o contexto do projeto, divida as "
        "tarefas e me entregue as instruções e os prompts prontos para eu criar e rodar cada instância manualmente. "
        "Para cada tarefa, escreva uma linha com o nome recomendado da instância"
    )
    assert default_orchestrator_prompt("pt", "autonomous") == (
        "Olá, você é o orquestrador desta sessão no FNK Swarm. Divida as tarefas e crie as instâncias "
        "necessárias usando o comando 'fnk-swarm spawn --name <nome> --prompt <instrucao>'."
    )


@pytest.mark.parametrize("lang", LANGUAGES)
def test_autonomous_prompt_teaches_spawn_command(lang):
    prompt = default_orchestrator_prompt(lang, "autonomous")
    assert re.search(r"'fnk-swarm spawn --name <[^>]+> --prompt <[^>]+>'", prompt)
    assert re.search(r"FNK[ -]Swarm", prompt)  # alemão: "FNK-Swarm-Sitzung"
    assert default_orchestrator_prompt(lang, "guided") != prompt


def test_prompts_are_actually_translated():
    guided = {default_orchestrator_prompt(lang, "guided") for lang in LANGUAGES}
    autonomous = {default_orchestrator_prompt(lang, "autonomous") for lang in LANGUAGES}
    assert len(guided) == len(autonomous) == 9


def test_t_formats_and_falls_back_to_english():
    assert t("notify.renamed", "pt", name="auth-api") == "Renomeada para auth-api."
    assert t("tab.settings", "xx") == "Settings"  # idioma desconhecido -> en
    assert t("tab.settings", None) == "Settings"
    assert t("no.such.key", "ja") == "no.such.key"
    assert t("session.info", "en", title="x") == "x  •  Agent: {agent}"  # kwarg faltando não quebra
    assert "{new}" in t("banner.instructions", "ko")  # sem kwargs: texto cru


def test_cjk_labels_are_double_width():
    assert cell_len(LANGUAGE_LABELS["zh"]) == 4 and len(LANGUAGE_LABELS["zh"]) == 2
    assert cell_len(t("tab.terminal", "ja")) == 2 * len(t("tab.terminal", "ja"))


@pytest.mark.parametrize("lang", LANGUAGES)
def test_guided_prompt_asks_for_isolated_text_blocks(lang):
    prompt = default_orchestrator_prompt(lang, "guided")
    assert "```text" in prompt and "auth-api" in prompt
    assert prompt.startswith(t("orchestrator.guided", lang))  # base + regra de formatação


@pytest.mark.parametrize("lang", LANGUAGES)
def test_old_guided_default_is_still_recognized(lang):
    old = t("orchestrator.guided", lang)  # padrão das versões anteriores (sem a regra de blocos)
    assert is_default_prompt(old, lang, "guided")
    assert is_default_prompt(default_orchestrator_prompt(lang, "guided"), lang, "guided")
    assert not is_default_prompt("meu prompt", lang, "guided")
    assert not is_default_prompt(old, lang, "autonomous")


def test_removed_language_shortcut_keys():
    for key in ("banner.lang_hint", "footer.language", "help.language", "notify.language"):
        assert key not in KEYS
    for key in ("copy.label", "copy.prompt", "help.rename", "help.copy_prompt", "name.new_title"):
        assert key in KEYS
