from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

import platformdirs
import pytest

from fnk_swarm.core import paths
from fnk_swarm.core.config import (
    THEME_PRESETS,
    AppConfig,
    ConfigError,
    Settings,
    load_config,
    load_settings,
    save_config,
)
from fnk_swarm.core.i18n import LANGUAGES, default_orchestrator_prompt
from fnk_swarm.core.legacy_prompts import LEGACY_PROMPTS


def test_default_dirs_come_from_platformdirs(monkeypatch):
    monkeypatch.delenv("FNK_SWARM_DATA_DIR", raising=False)
    assert paths.resolve_data_dir() == Path(platformdirs.user_data_dir("fnk-swarm", appauthor=False)).resolve()
    assert paths.resolve_config_dir() == Path(platformdirs.user_config_dir("fnk-swarm", appauthor=False)).resolve()


def test_config_json_location(tmp_path):
    assert paths.config_file(tmp_path) == tmp_path / "config.json"
    assert Settings(config_dir=tmp_path).config_path == tmp_path / "config.json"
    assert paths.spawn_queue_dir(tmp_path) == tmp_path / "spawn-queue"


def test_data_dir_inside_repo_is_refused(monkeypatch):
    assert paths.REPO_ROOT is not None
    with pytest.raises(paths.UnsafeDataDirError):
        paths.resolve_data_dir(str(paths.REPO_ROOT / "data"))
    monkeypatch.setenv("FNK_SWARM_DATA_DIR", str(paths.REPO_ROOT / "data"))
    with pytest.raises(ConfigError):
        load_settings()


def test_defaults():
    c = AppConfig()
    assert (c.language, c.theme_preset, c.custom_accent, c.default_agent) == ("en", "fnk-orange", "#FF9900", "claude")
    assert c.auto_start_orchestrator is True and c.orchestrator_mode == "guided"
    assert c.orchestrator_prompt == default_orchestrator_prompt("en", "guided")
    assert c.accent == "#FF9900"


def test_save_and_load_roundtrip_utf8(tmp_path):
    path = tmp_path / "cfg" / "config.json"
    original = AppConfig(language="ja", theme_preset="custom", custom_accent="#123ABC",
                         default_agent="opencode", auto_start_orchestrator=False,
                         orchestrator_mode="autonomous", orchestrator_prompt="プロンプト ◆ ação")
    save_config(original, path)
    raw = path.read_text(encoding="utf-8")
    assert "プロンプト ◆ ação" in raw  # UTF-8 legível, sem \\u escapes
    assert load_config(path) == original
    assert load_config(path).accent == "#123ABC"
    assert not path.with_name("config.json.tmp").exists()


def test_load_missing_or_corrupt_returns_defaults(tmp_path):
    assert load_config(tmp_path / "nope.json") == AppConfig()
    bad = tmp_path / "bad.json"
    bad.write_text("{ not json", encoding="utf-8")
    assert load_config(bad) == AppConfig()


def test_invalid_fields_fall_back_to_defaults(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({
        "language": "xx", "theme_preset": "neon", "custom_accent": "orange",
        "default_agent": "  ", "auto_start_orchestrator": "yes", "check_updates": 1, "orchestrator_mode": "chaos",
        "orchestrator_prompt": 42,
    }), encoding="utf-8")
    assert load_config(path) == AppConfig()


def test_presets():
    assert THEME_PRESETS == {"fnk-orange": "#FF9900", "terminal-green": "#00E58A", "arctic-white": "#FFFFFF"}
    for name, hex_ in THEME_PRESETS.items():
        assert AppConfig(theme_preset=name).accent == hex_
    assert AppConfig(theme_preset="custom", custom_accent="#abcdef").accent == "#ABCDEF"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_language_change_updates_untouched_prompt(lang):
    c = AppConfig().with_changes(language=lang)
    assert c.orchestrator_prompt == default_orchestrator_prompt(lang, "guided")


def test_mode_change_updates_untouched_prompt():
    c = AppConfig(language="pt").with_changes(orchestrator_mode="autonomous")
    assert c.orchestrator_prompt == default_orchestrator_prompt("pt", "autonomous")
    assert "fnk-swarm delete <numero>" in c.orchestrator_prompt
    back = c.with_changes(orchestrator_mode="guided", language="de")
    assert back.orchestrator_prompt == default_orchestrator_prompt("de", "guided")


def test_custom_prompt_is_preserved():
    c = AppConfig(orchestrator_prompt="my own prompt")
    assert c.with_changes(language="ru").orchestrator_prompt == "my own prompt"
    assert c.with_changes(orchestrator_mode="autonomous").orchestrator_prompt == "my own prompt"


def test_explicit_prompt_wins_and_empty_prompt_resets():
    c = AppConfig().with_changes(language="es", orchestrator_prompt="x")
    assert c.orchestrator_prompt == "x"
    assert AppConfig(language="ko", orchestrator_prompt="  ").orchestrator_prompt == default_orchestrator_prompt("ko", "guided")


def test_sync_persists_through_file(tmp_path):
    path = tmp_path / "config.json"
    save_config(AppConfig(), path)
    updated = load_config(path).with_changes(language="zh")
    save_config(updated, path)
    assert load_config(path).orchestrator_prompt == default_orchestrator_prompt("zh", "guided")


def test_api_key_comes_from_env(monkeypatch):
    monkeypatch.setenv("FNK_TEST_KEY", "  secret  ")
    assert Settings.api_key("FNK_TEST_KEY") == "secret"
    monkeypatch.delenv("FNK_TEST_KEY")
    assert Settings.api_key("FNK_TEST_KEY") is None


def test_load_settings_reads_utf8_dotenv(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("FNK_SWARM_CONFIG_DIR=" + str(tmp_path / "cfg ✓") + "\n# comentário açaí\n",
                                   encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("FNK_SWARM_CONFIG_DIR", raising=False)
    monkeypatch.delenv("FNK_SWARM_DATA_DIR", raising=False)
    settings = load_settings()
    monkeypatch.delenv("FNK_SWARM_CONFIG_DIR", raising=False)
    assert settings.config_dir == (tmp_path / "cfg ✓").resolve()


@pytest.mark.parametrize("mode", ["guided", "autonomous"])
@pytest.mark.parametrize("lang", LANGUAGES)
def test_saved_old_default_prompts_migrate_to_new_default(tmp_path, lang, mode):
    path = tmp_path / "config.json"
    raw = {"language": lang, "orchestrator_mode": mode}
    for old in LEGACY_PROMPTS[lang][mode]:
        path.write_text(json.dumps({**raw, "orchestrator_prompt": old}), encoding="utf-8")
        assert load_config(path).orchestrator_prompt == default_orchestrator_prompt(lang, mode)
        # Padrão antigo com um acréscimo do usuário já é um prompt dele: fica como está.
        path.write_text(json.dumps({**raw, "orchestrator_prompt": old + " Use TDD."}), encoding="utf-8")
        assert load_config(path).orchestrator_prompt == old + " Use TDD."


def test_old_portuguese_default_is_frozen():
    assert LEGACY_PROMPTS["pt"]["guided"][0] == (
        "Olá, você é o orquestrador desta sessão no FNK Swarm. Analise o contexto do projeto, divida as "
        "tarefas e me entregue as instruções e os prompts prontos para eu criar e rodar cada instância manualmente."
    )


def test_old_default_still_syncs_on_language_change():
    old = AppConfig(language="fr", orchestrator_prompt=LEGACY_PROMPTS["fr"]["guided"][0])
    assert old.with_changes(language="ja").orchestrator_prompt == default_orchestrator_prompt("ja", "guided")


@pytest.mark.skipif(sys.platform == "win32", reason="o Windows não tem FIFO")
def test_dotenv_can_be_a_pipe(monkeypatch, tmp_path):
    """Gerenciadores de senha entregam o `.env` assim, sem gravar as chaves em disco."""
    monkeypatch.setenv("FNK_SWARM_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setenv("FNK_A", "")  # para o monkeypatch desfazer o que o dotenv gravar
    monkeypatch.delenv("FNK_A")
    os.mkfifo(tmp_path / ".env")
    writer = threading.Thread(target=lambda: (tmp_path / ".env").write_text("FNK_A=chave ✓\n", encoding="utf-8"), daemon=True)
    writer.start()
    load_settings(tmp_path)
    assert Settings.api_key("FNK_A") == "chave ✓"


def test_load_settings_uses_cwd_env_then_config_dir_env(monkeypatch, tmp_path):
    project, cfg = tmp_path / "projeto", tmp_path / "cfg"
    project.mkdir()
    cfg.mkdir()
    (project / ".env").write_text("FNK_A=projeto ✓\n", encoding="utf-8")
    (cfg / ".env").write_text("FNK_A=global\nFNK_B=global ✓\n", encoding="utf-8")
    for var in ("FNK_A", "FNK_B", "FNK_SWARM_DATA_DIR"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("FNK_SWARM_CONFIG_DIR", str(cfg))
    try:
        settings = load_settings(project)
        assert settings.config_dir == cfg.resolve()
        assert Settings.api_key("FNK_A") == "projeto ✓"  # o .env do projeto vence
        assert Settings.api_key("FNK_B") == "global ✓"  # fallback do config dir
    finally:
        monkeypatch.delenv("FNK_A", raising=False)
        monkeypatch.delenv("FNK_B", raising=False)
