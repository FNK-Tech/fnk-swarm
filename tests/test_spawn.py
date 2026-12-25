from __future__ import annotations

import json

import pytest

from fnk_swarm.cli import build_parser, main
from fnk_swarm.core import spawn
from fnk_swarm.core.paths import spawn_queue_dir


def test_enqueue_and_drain_in_order(tmp_path):
    spawn.enqueue(tmp_path, "first", "tarefa ✓ 一")
    spawn.enqueue(tmp_path, "second", "segunda", agent="opencode")
    files = list(spawn_queue_dir(tmp_path).glob("*.json"))
    assert len(files) == 2 and not list(spawn_queue_dir(tmp_path).glob("*.tmp"))
    requests = spawn.drain(tmp_path)
    assert [(r.name, r.prompt, r.agent) for r in requests] == [
        ("first", "tarefa ✓ 一", None), ("second", "segunda", "opencode")]
    assert spawn.drain(tmp_path) == []


def test_order_is_kept_even_with_identical_timestamps(tmp_path, monkeypatch):
    monkeypatch.setattr(spawn.time, "time_ns", lambda: 1)  # relógio grosso, como no Windows
    for i in range(20):
        spawn.enqueue(tmp_path, f"n{i}", "p")
    assert [r.name for r in spawn.drain(tmp_path, limit=50)] == [f"n{i}" for i in range(20)]


def test_drain_discards_invalid_files(tmp_path):
    queue = spawn_queue_dir(tmp_path)
    queue.mkdir(parents=True)
    (queue / "0-bad.json").write_text("{oops", encoding="utf-8")
    (queue / "1-empty.json").write_text(json.dumps({"name": "", "prompt": "x"}), encoding="utf-8")
    spawn.enqueue(tmp_path, "ok", "go")
    assert [r.name for r in spawn.drain(tmp_path)] == ["ok"]
    assert not list(queue.iterdir())


def test_enqueue_rejects_empty(tmp_path):
    with pytest.raises(ValueError):
        spawn.enqueue(tmp_path, " ", "x")


def test_drain_without_queue_dir(tmp_path):
    assert spawn.drain(tmp_path / "missing") == []


def test_cli_spawn_writes_to_data_dir(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FNK_SWARM_DATA_DIR", str(tmp_path))
    with pytest.raises(SystemExit) as exc:
        main(["spawn", "--name", "lint", "--agent", "claude", "--prompt", "rode o lint <agora>"])
    assert exc.value.code == 0
    assert "queued 'lint'" in capsys.readouterr().out
    [request] = spawn.drain(tmp_path)
    assert (request.name, request.agent, request.prompt) == ("lint", "claude", "rode o lint <agora>")


def test_cli_spawn_requires_name_and_prompt():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["spawn", "--name", "x"])
