from __future__ import annotations

import re
import shlex
import string

import pytest
from rich.cells import cell_len

from fnk_swarm.cli import build_parser
from fnk_swarm.core.i18n import (
    KEYS,
    LANGUAGE_LABELS,
    LANGUAGES,
    STRINGS,
    command_rules,
    default_orchestrator_prompt,
    is_default_prompt,
    t,
)
from fnk_swarm.core.legacy_prompts import LEGACY_PROMPTS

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


PT_RULE = (
    "Você é o orquestrador desta sessão do FNK Swarm. Seu papel é só ler e orquestrar: não edite, crie nem apague "
    "arquivos e não execute a tarefa você mesmo. Não analise o projeto nem comece nada por conta própria: aja "
    "apenas sobre o que o usuário pedir e, se o pedido não estiver claro, pergunte antes. "
)


def test_portuguese_orchestrator_prompts_match_spec():
    assert default_orchestrator_prompt("pt", "guided").startswith(
        PT_RULE + "Quando o usuário disser o que quer, leia só o necessário, divida o trabalho em tarefas e "
        "entregue os prompts prontos para ele criar cada instância. "
        "Para cada tarefa, escreva uma linha com o nome recomendado da instância"
    )
    assert default_orchestrator_prompt("pt", "autonomous") == (
        "Você é o orquestrador desta sessão do FNK Swarm: você lê e coordena, e as instâncias fazem as "
        "mudanças. Não edite, crie nem apague arquivos você mesmo. Aja apenas sobre o que o usuário pedir e, "
        "se o pedido não estiver claro, pergunte antes. Se o pedido só exigir ler, explicar ou planejar, faça "
        "você mesmo e responda. Se exigir mudanças, entregue o trabalho a instâncias. Só apague instâncias quando o usuário pedir, com o comando 'fnk-swarm delete <numero>'."
    )


@pytest.mark.parametrize("lang", LANGUAGES)
def test_autonomous_prompt_teaches_delete_and_leaves_new_to_the_command_rules(lang):
    prompt = default_orchestrator_prompt(lang, "autonomous")
    assert "fnk-swarm new" not in prompt
    assert re.search(r"'fnk-swarm delete <[^>]+>'", prompt) and "spawn" not in prompt
    assert re.search(r"FNK[ -]Swarm", prompt)  # alemão: "FNK-Swarm-Sitzung"
    assert default_orchestrator_prompt(lang, "guided") != prompt


@pytest.mark.parametrize("lang", LANGUAGES)
def test_command_rules_teach_the_real_commands(lang):
    guided, autonomous = command_rules(lang, "guided"), command_rules(lang, "autonomous")
    for rule in (guided, autonomous):
        assert "'fnk-swarm result <" in rule and "'fnk-swarm wait'" in rule and "600000" in rule
        assert "~/.claude" in rule and "--full" in rule
    assert "'fnk-swarm send <" in autonomous and "fnk-swarm send" not in guided and "fnk-swarm new" not in guided
    # O que a regra manda digitar é o que o comando aceita, e o texto chega por um heredoc sem expansão.
    line, prompt, end, wait = autonomous[autonomous.index("fnk-swarm new --name"):].splitlines()[:4]
    line, heredoc = line.split(" <<")
    args = build_parser().parse_args([a for a in shlex.split(line)[1:] if a not in ("--prompt", "-")])
    assert args.command == "new" and args.name and line.endswith("--prompt -")
    assert (heredoc, end, wait) == ("'EOF'", "EOF", "fnk-swarm wait") and prompt.startswith("<")
    commands = set(re.findall(r"fnk-swarm ([a-z]+)", autonomous))
    assert commands == {"new", "wait", "send", "result", "merge", "resume"}
    assert "'--mcp <" in autonomous and "'--mcp <" not in command_rules(lang, "autonomous", light=False)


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
@pytest.mark.parametrize("mode,other,count", [("guided", "autonomous", 2), ("autonomous", "guided", 4)])
def test_old_defaults_are_still_recognized(lang, mode, other, count):
    current = default_orchestrator_prompt(lang, mode)
    assert is_default_prompt(current, lang, mode)
    assert not is_default_prompt("meu prompt", lang, mode)
    old = LEGACY_PROMPTS[lang][mode]
    assert len(set(old)) == count and current not in old
    for text in old:
        assert is_default_prompt(text, lang, mode) and not is_default_prompt(text, lang, other)


def test_removed_language_shortcut_keys():
    for key in ("banner.lang_hint", "footer.language", "help.language", "notify.language"):
        assert key not in KEYS
    for key in ("copy.label", "copy.prompt", "help.rename", "help.copy_prompt", "name.new_title"):
        assert key in KEYS
