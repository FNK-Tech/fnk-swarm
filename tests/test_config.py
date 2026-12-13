from __future__ import annotations

from pathlib import Path

import platformdirs
import pytest

from fnk_swarm.core import paths
from fnk_swarm.core.config import ConfigError, Settings, load_settings
from fnk_swarm.core.providers import create_provider


def test_default_dirs_come_from_platformdirs(monkeypatch):
    monkeypatch.delenv("FNK_SWARM_DATA_DIR", raising=False)
    assert paths.resolve_data_dir() == Path(platformdirs.user_data_dir("fnk-swarm", appauthor=False)).resolve()
    assert paths.resolve_config_dir() == Path(platformdirs.user_config_dir("fnk-swarm", appauthor=False)).resolve()
    assert paths.default_data_dir().name == "fnk-swarm"


def test_db_and_logs_live_in_data_dir(tmp_path):
    assert paths.db_path(tmp_path) == tmp_path / "fnk-swarm.db"
    assert paths.log_dir(tmp_path) == tmp_path / "logs"


def test_data_dir_inside_repo_is_refused():
    assert paths.REPO_ROOT is not None
    with pytest.raises(paths.UnsafeDataDirError):
        paths.resolve_data_dir(str(paths.REPO_ROOT / "data"))
    with pytest.raises(paths.UnsafeDataDirError):
        paths.resolve_config_dir(str(paths.REPO_ROOT / "config"))


def test_load_settings_rejects_repo_data_dir(monkeypatch):
    monkeypatch.setenv("FNK_SWARM_DATA_DIR", str(paths.REPO_ROOT / "data"))
    with pytest.raises(ConfigError):
        load_settings()


def test_load_settings_reads_utf8_dotenv(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("FNK_SWARM_MOCK_DELAY=0.5\n# comentário ✓ açaí\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("FNK_SWARM_MOCK_DELAY", raising=False)
    monkeypatch.delenv("FNK_SWARM_DATA_DIR", raising=False)
    settings = load_settings()
    monkeypatch.delenv("FNK_SWARM_MOCK_DELAY", raising=False)
    assert settings.mock_delay == 0.5
    assert settings.data_dir is not None and settings.config_dir is not None


def test_ensure_data_dir_creates_nested(tmp_path):
    target = tmp_path / "a" / "b"
    assert paths.ensure_data_dir(target).is_dir()


def test_api_key_comes_from_env(monkeypatch):
    monkeypatch.setenv("FNK_TEST_KEY", "  secret  ")
    assert Settings.api_key("FNK_TEST_KEY") == "secret"
    monkeypatch.delenv("FNK_TEST_KEY")
    assert Settings.api_key("FNK_TEST_KEY") is None


def test_unknown_provider():
    with pytest.raises(ConfigError):
        create_provider(Settings(provider="nope"))
