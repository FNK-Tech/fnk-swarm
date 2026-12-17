from __future__ import annotations

import json
import shutil
import subprocess
import sys
import zipfile
from contextlib import nullcontext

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


def test_install_source_does_not_open_the_launcher_zip(tmp_path, monkeypatch):
    launcher = tmp_path / "fnk-swarm.exe"
    with zipfile.ZipFile(launcher, "w") as bundle:
        bundle.writestr("__main__.py", "")
    site = tmp_path / "site"
    info = site / "fnk_swarm-0.1.0.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text("Name: fnk-swarm\nVersion: 0.1.0\n", encoding="utf-8")
    (info / "direct_url.json").write_text(git_receipt(), encoding="utf-8")
    monkeypatch.setattr(sys, "path", [str(launcher), str(site)])
    assert install_source() == SRC
    launcher.rename(tmp_path / "moved.exe")  # no Windows falha se alguém o deixou aberto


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
    monkeypatch.setattr(update, "executables_aside", nullcontext)  # não mexe no venv dos testes
    monkeypatch.setattr(update.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr("fnk_swarm.app.subprocess.run",
                        lambda argv, check: ran.append(argv) or type("R", (), {"returncode": 0})())
    with pytest.raises(SystemExit) as exc:
        main(["update"])
    assert exc.value.code == 0
    assert ran == [["/bin/uv", "tool", "install", "--force", f"git+{SRC.url}"]]


def fake_env(tmp_path):
    scripts = tmp_path / "tools" / "fnk-swarm" / "Scripts"
    scripts.mkdir(parents=True)
    (scripts / "python.exe").write_text("old", encoding="utf-8")
    return scripts.parent, scripts / "python.exe"


def test_update_on_windows_moves_running_executables_aside(tmp_path):
    prefix, exe = fake_env(tmp_path)
    with update.executables_aside(prefix, windows=True) as moved:
        assert not exe.exists() and len(moved) == 1 and moved[0].is_file()
        assert prefix not in moved[0].parents  # fora do ambiente que o uv apaga
        exe.write_text("new", encoding="utf-8")  # o uv recriou o ambiente
    assert exe.read_text(encoding="utf-8") == "new" and not moved[0].exists()


def test_update_on_windows_moves_the_launcher_in_path_too(tmp_path):
    prefix, _ = fake_env(tmp_path)
    launcher = tmp_path / "bin" / "fnk-swarm.exe"
    launcher.parent.mkdir()
    launcher.write_text("old", encoding="utf-8")
    leftover = launcher.with_name(f"fnk-swarm.exe{update.OLD_MARK}1")
    leftover.write_text("older", encoding="utf-8")
    (prefix / "uv-receipt.toml").write_text(
        f'[tool]\nentrypoints = [{{ name = "fnk-swarm", install-path = "{launcher.as_posix()}" }}]\n',
        encoding="utf-8")
    with update.executables_aside(prefix, windows=True) as moved:
        assert not launcher.exists() and not leftover.exists() and len(moved) == 2
    assert launcher.read_text(encoding="utf-8") == "old"
    assert list(launcher.parent.iterdir()) == [launcher]


def test_update_restores_executables_when_uv_fails(tmp_path):
    prefix, exe = fake_env(tmp_path)
    with update.executables_aside(prefix, windows=True):
        pass  # sem rede, por exemplo: o uv sai sem tocar no ambiente
    assert exe.read_text(encoding="utf-8") == "old"


def test_update_leaves_executables_alone_outside_windows(tmp_path):
    prefix, exe = fake_env(tmp_path)
    with update.executables_aside(prefix, windows=False) as moved:
        assert moved == [] and exe.is_file()


@pytest.mark.skipif(sys.platform != "win32", reason="só o Windows trava o .exe em uso")
def test_running_executable_can_be_moved_aside(tmp_path):
    prefix, exe = fake_env(tmp_path)
    shutil.copy(shutil.which("ping"), exe)
    process = subprocess.Popen([str(exe), "-n", "30", "127.0.0.1"], stdout=subprocess.DEVNULL)
    try:
        with update.executables_aside(prefix, windows=True):
            shutil.rmtree(prefix)  # é o que o uv faz
            assert process.poll() is None
    finally:
        process.kill()
        process.wait()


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
