from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from fnk_swarm import __version__
from fnk_swarm import app as app_module
from fnk_swarm.app import FnkSwarmApp
from fnk_swarm.cli import main
from fnk_swarm.core.config import Settings
from fnk_swarm.widgets import Banner

from .conftest import WIDE


@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_version_flag_exits_before_textual(flag, capsys):
    with pytest.raises(SystemExit) as exc:
        main([flag])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"fnk-swarm {__version__}"


def test_help_flag(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "fnk-swarm" in out and "spawn" in out and "--version" in out


def test_module_entry_point_runs_from_any_folder(tmp_path):
    result = subprocess.run([sys.executable, "-m", "fnk_swarm", "--version"], cwd=tmp_path,
                            capture_output=True, text=True, encoding="utf-8", check=True)
    assert result.stdout.strip() == f"fnk-swarm {__version__}"


def test_commands_do_not_load_the_interface():
    """O Orquestrador roda `fnk-swarm` a cada passo; carregar o Textual custava mais de 2 s em cada um."""
    code = ("import sys, fnk_swarm.cli\n"
            "print(*sorted({m.split('.')[0] for m in sys.modules} & {'textual', 'rich', 'asyncio', 'dotenv', 'platformdirs'}))\n"
            "print('fnk_swarm.app' in sys.modules)")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8", check=True)
    assert result.stdout.split() == ["False"]


def test_output_in_a_pipe_is_utf8_whatever_the_system_encoding(tmp_path):
    """No Windows, a saída num pipe seria cp1252: um nome em japonês ou um emoji derrubava o comando."""
    from fnk_swarm.core import results

    results.open_board(tmp_path, "app")
    results.publish(tmp_path, "app", results.Record(1, "日本語 ✅", "claude", "ok", 1, "feito → ok"))
    env = {k: v for k, v in os.environ.items() if k not in {"PYTHONUTF8", "PYTHONIOENCODING"}}
    env |= {"FNK_SWARM_DATA_DIR": str(tmp_path), "FNK_SWARM_APP_ID": "app", "PYTHONIOENCODING": "cp1252"}
    result = subprocess.run([sys.executable, "-m", "fnk_swarm", "result", "1"], env=env, capture_output=True, check=False)
    assert result.returncode == 0, result.stderr
    assert "1 · 日本語 ✅ (claude): done" in result.stdout.decode("utf-8") and "feito → ok" in result.stdout.decode("utf-8")


async def test_first_run_picks_installed_agent_and_saves(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "first_available_agent", lambda: "opencode")
    app = FnkSwarmApp(settings=Settings(data_dir=tmp_path / "d", config_dir=tmp_path / "c"), persist=True)
    assert app.config.default_agent == "opencode"
    saved = json.loads((tmp_path / "c" / "config.json").read_text(encoding="utf-8"))
    assert saved["default_agent"] == "opencode"


async def test_existing_config_is_not_redetected(tmp_path, monkeypatch):
    (tmp_path / "c").mkdir()
    (tmp_path / "c" / "config.json").write_text('{"default_agent": "aider"}', encoding="utf-8")
    monkeypatch.setattr(app_module, "first_available_agent", lambda: "claude")
    app = FnkSwarmApp(settings=Settings(data_dir=tmp_path / "d", config_dir=tmp_path / "c"), persist=True)
    assert app.config.default_agent == "aider"


async def test_no_agent_installed_shows_warning(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "first_available_agent", lambda: None)
    monkeypatch.setattr(app_module, "find_executable", lambda name: None)  # nada no PATH
    app = FnkSwarmApp(settings=Settings(data_dir=tmp_path / "d", config_dir=tmp_path / "c"),
                      persist=True, agents=())
    async with app.run_test(size=WIDE) as pilot:
        await pilot.pause()
        assert app.agents_missing and app.sessions == {}  # sem Orquestrador fadado a falhar
        assert not (tmp_path / "c" / "config.json").exists()  # detecta de novo na próxima abertura
        text = "\n".join("".join(seg.text for seg in strip) for strip in app.screen._compositor.render_strips())
        assert "No agent CLI found in PATH. Install Claude Code" in " ".join(text.split())


def test_package_metadata_matches_and_ships_css():
    import tomllib
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["version"] == __version__  # `--version` e o wheel não divergem
    assert "License :: Other/Proprietary License" in project["project"]["classifiers"]
    wheel = project["tool"]["hatch"]["build"]["targets"]["wheel"]
    assert "src/fnk_swarm/styles/*.tcss" in wheel["include"]
    for name in ("LICENSE", "CONTRIBUTING.md", "assets/logo.svg",
                 "scripts/install.sh", "scripts/install.ps1"):
        assert (root / name).is_file(), name


def test_installer_stops_at_once_without_git(tmp_path):
    """Sem git o `uv` falharia no meio, e o app não criaria worktrees: avisa antes de instalar qualquer coisa."""
    from pathlib import Path

    windows = sys.platform == "win32"
    script = Path(__file__).resolve().parents[1] / "scripts" / ("install.ps1" if windows else "install.sh")
    text = script.read_text(encoding="utf-8")
    assert text.index("git is required") < text.index("astral.sh")  # se cair, o teste não chega a baixar nada
    argv = [str(script)]
    if windows:
        shell = Path(os.environ["SYSTEMROOT"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        argv = [str(shell), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", *argv]
    else:
        argv = ["/bin/sh", *argv]
    done = subprocess.run(argv, env={**os.environ, "PATH": str(tmp_path)}, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=60)
    assert done.returncode == 1 and "git is required" in done.stderr and "Installing" not in done.stdout


def test_readme_in_all_nine_languages_with_switcher():
    """README.md (pt, principal) + README.<idioma>.md para os outros 8 idiomas da ferramenta."""
    import re
    from pathlib import Path

    from fnk_swarm.core.i18n import LANGUAGES

    root = Path(__file__).resolve().parents[1]
    files = {lang: root / ("README.md" if lang == "pt" else f"README.{lang}.md") for lang in LANGUAGES}
    shapes = set()
    for lang, path in files.items():
        text = path.read_text(encoding="utf-8")
        switcher = next(line for line in text.splitlines() if line.startswith("🌐 "))
        links = re.findall(r"\]\((README[^)]*\.md)\)", switcher)
        assert sorted([*links, path.name]) == sorted(p.name for p in files.values()), lang
        assert "assets/logo.svg" in text and "LICENSE" in text and "CONTRIBUTING.md" in text
        # mesmas seções, blocos de código e linhas da tabela de atalhos em todas as traduções
        shapes.add((text.count("\n## "), text.count("```"), text.count("\n| `")))
    assert len(shapes) == 1, shapes
