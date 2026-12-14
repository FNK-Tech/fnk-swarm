from __future__ import annotations

import json

import pytest

from fnk_swarm.app import main
from fnk_swarm.core import update
from fnk_swarm.core.update import InstallSource, install_source, update_available

from .conftest import make_app
from .test_layout_i18n import assert_inside_screen

SRC = InstallSource("https://github.com/FNK-Tech/fnk-swarm", "a" * 40)


def git_receipt(**vcs) -> str:
    return json.dumps({"url": SRC.url, "vcs_info": {"vcs": "git", "commit_id": SRC.commit, **vcs}})


def test_install_source_reads_git_receipt():
    assert install_source(git_receipt()) == SRC
    src = install_source(git_receipt(requested_revision="main"))
    assert src.requirement == f"git+{SRC.url}@main"


@pytest.mark.parametrize("raw", [
    json.dumps({"url": "file:///x", "dir_info": {"editable": True}}),  # --editable
    json.dumps({"url": "x", "vcs_info": {"vcs": "hg", "commit_id": "1"}}),
    "not json", "", "[]",
])
def test_install_source_ignores_non_git(raw):
    assert install_source(raw) is None


def test_update_available_compares_commits_and_caches_for_a_day(tmp_path):
    calls = []

    def fetch(source):
        calls.append(source)
        return "b" * 40

    assert update_available(tmp_path, source=SRC, now=1000, fetch=fetch) is True
    assert update_available(tmp_path, source=SRC, now=1000 + 3600, fetch=fetch) is True
    assert len(calls) == 1  # mesmo dia: usa o cache
    update_available(tmp_path, source=SRC, now=1000 + update.CHECK_INTERVAL + 1, fetch=fetch)
    assert len(calls) == 2
    same = InstallSource(SRC.url, "b" * 40)  # depois de atualizar: commit igual, sem aviso
    assert update_available(tmp_path, source=same, now=1000 + update.CHECK_INTERVAL + 2, fetch=fetch) is False


def test_update_available_is_silent_offline_or_without_git_source(tmp_path):
    assert update_available(tmp_path, source=SRC, fetch=lambda s: None) is False
    assert not (tmp_path / update.CACHE_FILE).exists()  # falha não é guardada
    (tmp_path / update.CACHE_FILE).write_text("garbage", encoding="utf-8")
    assert update_available(tmp_path, source=SRC, fetch=lambda s: SRC.commit) is False


def test_update_command_without_git_source(monkeypatch, capsys):
    monkeypatch.setattr(update, "install_source", lambda: None)
    with pytest.raises(SystemExit) as exc:
        main(["update"])
    assert exc.value.code == 1 and "git pull" in capsys.readouterr().err


def test_update_command_runs_uv(monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(update, "install_source", lambda: SRC)
    monkeypatch.setattr(update.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr("fnk_swarm.app.subprocess.run",
                        lambda argv, check: ran.append(argv) or type("R", (), {"returncode": 0})())
    with pytest.raises(SystemExit) as exc:
        main(["update"])
    assert exc.value.code == 0
    assert ran == [["/bin/uv", "tool", "install", "--force", f"git+{SRC.url}"]]


@pytest.mark.parametrize("lang,size", [("en", (130, 38)), ("ja", (44, 16))])
async def test_app_shows_update_hint(tmp_path, lang, size):
    app = make_app(tmp_path, language=lang)
    async with app.run_test(size=size) as pilot:
        hint = app.query_one("#update-hint")
        assert hint.region.width == 0
        assert await app.check_for_update(source=SRC, fetch=lambda s: "b" * 40)
        await pilot.pause()
        assert app.update_ready and hint.region.width > 0
        assert "↑" in str(hint.render())
        assert any("fnk-swarm update" in n.message for n in app._notifications)
        assert_inside_screen(app, f"{lang} {size} update hint")


@pytest.mark.parametrize("enabled", [True, False])
async def test_startup_check_respects_settings_switch(tmp_path, monkeypatch, enabled):
    calls = []
    monkeypatch.setattr(update, "update_available", lambda *a, **k: calls.append(a) or True)
    app = make_app(tmp_path, check_updates=enabled)
    app.check_updates = True  # como no main()
    async with app.run_test() as pilot:
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert app.update_ready is enabled and len(calls) == int(enabled)
