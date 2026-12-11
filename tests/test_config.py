from __future__ import annotations

from pathlib import Path

import pytest

from fnk_swarm.core import paths
from fnk_swarm.core.config import ConfigError, load_settings
from fnk_swarm.core.providers import create_provider
from fnk_swarm.core.config import Settings


def test_default_data_dir_outside_repo(monkeypatch):
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.delenv("FNK_SWARM_DATA_DIR", raising=False)
    path = paths.resolve_data_dir()
    assert path == (Path.home() / ".local" / "share" / "fnk-swarm").resolve()


def test_data_dir_inside_repo_is_refused():
    assert paths.REPO_ROOT is not None
    with pytest.raises(paths.UnsafeDataDirError):
        paths.resolve_data_dir(str(paths.REPO_ROOT / "data"))


def test_load_settings_rejects_repo_data_dir(monkeypatch):
    monkeypatch.setenv("FNK_SWARM_DATA_DIR", str(paths.REPO_ROOT / "data"))
    with pytest.raises(ConfigError):
        load_settings()


def test_api_key_comes_from_env(monkeypatch):
    monkeypatch.setenv("FNK_TEST_KEY", "  secret  ")
    assert Settings.api_key("FNK_TEST_KEY") == "secret"
    monkeypatch.delenv("FNK_TEST_KEY")
    assert Settings.api_key("FNK_TEST_KEY") is None


def test_unknown_provider():
    with pytest.raises(ConfigError):
        create_provider(Settings(provider="nope"))
