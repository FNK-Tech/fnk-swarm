"""A fila é uma só por usuário: cada app aberto só consome os pedidos dos próprios agentes."""

from __future__ import annotations

import json
import os
import time

import pytest

from fnk_swarm.app import main
from fnk_swarm.core import spawn
from fnk_swarm.core.paths import spawn_queue_dir

from .conftest import WIDE, make_app


def run_cli(*argv: str) -> int:
    with pytest.raises(SystemExit) as exc:
        main(list(argv))
    return exc.value.code


def queued(data_dir) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(spawn_queue_dir(data_dir).glob("*.json"))]


def test_cli_records_the_owner(tmp_path, monkeypatch):
    monkeypatch.setenv("FNK_SWARM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv(spawn.OWNER_ENV, "app-1")
    assert run_cli("new") == run_cli("delete", "1") == run_cli("spawn", "--name", "x", "--prompt", "y") == 0
    assert [(r["type"], r["owner"]) for r in queued(tmp_path)] == [
        ("new", "app-1"), ("delete", "app-1"), ("spawn", "app-1")]


def test_cli_outside_an_agent(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FNK_SWARM_DATA_DIR", str(tmp_path))
    monkeypatch.delenv(spawn.OWNER_ENV, raising=False)
    assert run_cli("delete", "3") == 2
    assert "no FNK Swarm is running in this folder" in capsys.readouterr().err
    assert not spawn_queue_dir(tmp_path).exists()
    assert run_cli("new", "--name", "solto") == 0  # qualquer app pode pegar
    assert spawn.drain(tmp_path, owner="app-9") == [spawn.SpawnRequest("solto")]


def test_other_apps_requests_are_untouched_and_do_not_use_the_limit(tmp_path):
    for _ in range(5):
        spawn.enqueue_delete(tmp_path, [3], owner="other")
    spawn.enqueue_new(tmp_path, name="mine", owner="me")
    spawn.enqueue(tmp_path, "free", "p")
    assert spawn.drain(tmp_path, limit=2, owner="me") == [spawn.SpawnRequest("mine"), spawn.SpawnRequest("free", "p")]
    assert [r["owner"] for r in queued(tmp_path)] == ["other"] * 5
    assert spawn.drain(tmp_path, owner="other") == [spawn.DeleteRequest((3,))] * 5


def test_ownerless_delete_in_the_queue_is_discarded(tmp_path):
    queue = spawn_queue_dir(tmp_path)
    queue.mkdir(parents=True)
    (queue / "0.json").write_text('{"type": "delete", "numbers": [1]}', encoding="utf-8")
    assert spawn.drain(tmp_path, owner="me") == [] and not list(queue.iterdir())


def test_leftovers_of_closed_apps_expire(tmp_path):
    old = spawn.enqueue_new(tmp_path, name="old", owner="closed")
    recent = spawn.enqueue_new(tmp_path, name="recent", owner="open")
    mine = spawn.enqueue_new(tmp_path, name="mine", owner="me")
    for path, age in ((old, spawn.STALE_SECONDS + 60), (recent, spawn.STALE_SECONDS - 600),
                      (mine, spawn.STALE_SECONDS + 60)):
        os.utime(path, (time.time() - age,) * 2)
    assert spawn.drain(tmp_path, owner="me") == [spawn.SpawnRequest("mine")]
    assert not old.exists() and recent.exists()


async def test_two_open_apps_do_not_mix_deletes(tmp_path):
    one, two = make_app(tmp_path), make_app(tmp_path)
    assert one.app_id != two.app_id
    assert one.agent_env()[spawn.OWNER_ENV] == one.app_id
    async with one.run_test(size=WIDE):
        await one.add_session()
        spawn.enqueue_delete(tmp_path / "data", [1], owner=two.app_id)
        await one.drain_spawn_queue()
        assert len(one.instances) == 1
        spawn.enqueue_delete(tmp_path / "data", [1], owner=one.app_id)
        await one.drain_spawn_queue()
        assert one.instances == []
    assert [r["owner"] for r in queued(tmp_path / "data")] == [two.app_id]
