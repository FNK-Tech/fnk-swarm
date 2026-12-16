"""Contas do `scripts/bench.py` (a execução real gasta tokens e não roda aqui)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bench.py"


@pytest.fixture(scope="module")
def bench():
    spec = importlib.util.spec_from_file_location("bench", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def usage(i, o, w, r):
    return dict(zip(("input_tokens", "output_tokens", "cache_creation_input_tokens",
                     "cache_read_input_tokens"), (i, o, w, r), strict=True))


def call(ident, *tools, **kw):
    return {"type": "assistant", "message": {"id": ident, "usage": usage(2, 1, 100, 50),
                                             "content": [{"type": "tool_use", "name": t} for t in tools]}, **kw}


def test_turns_split_the_accumulated_cost_and_count_unique_calls(bench):
    rows = bench.turn_rows([
        ("a", 1, call("m1", "Bash")), ("a", 1, call("m1", "Read")), ("a", 1, call("m2")),
        ("b", 1, call("x")),
        ("a", 1, {"type": "result", "usage": usage(4, 10, 200, 100), "total_cost_usd": 0.5}),
        ("b", 1, {"type": "result", "usage": usage(1, 1, 1, 1), "total_cost_usd": 0.1, "is_error": True}),
        ("a", 2, {"type": "result", "usage": usage(2, 5, 10, 300), "total_cost_usd": 0.6}),
    ])
    assert [(r["session"], r["turn"], r["calls"], r["tools"]) for r in rows] == [
        ("a", 1, 2, 2), ("b", 1, 1, 0), ("a", 2, 0, 0)]
    assert [round(r["cost"], 3) for r in rows] == [0.5, 0.1, 0.1]
    assert rows[0]["first_call"]["cache_creation_input_tokens"] == 100 and rows[1]["error"]
    total = bench.totals(rows)
    assert total["cache_read_input_tokens"] == 401 and round(total["cost"], 3) == 0.7


def test_fork_does_not_pay_again_for_the_shared_context(bench):
    def result(cost):
        return {"type": "result", "usage": usage(1, 1, 1, 1), "total_cost_usd": cost}

    rows = bench.turn_rows([("comum", 1, result(0.3)), ("a", 1, {"type": "fork", "of": "comum"}),
                            ("a", 1, result(0.35)), ("a", 2, result(0.45))])
    assert [round(r["cost"], 2) for r in rows] == [0.3, 0.05, 0.1]


def test_summary_averages_the_repetitions(bench):
    def run(cost, checks):
        row = {"session": "s", "turn": 1, **usage(1, 2, 3, 4), "cost": cost, "calls": 1, "tools": 0}
        return {"label": "antes", "task": "medium", "who": "solo", "rows": [row], "checks": checks, "seconds": 10}

    text = bench.summary([run(1.0, {"a": True, "b": True, "c": True}), run(2.0, {"a": True, "b": False, "c": True})])
    assert "| antes · medium · solo | 2 |" in text
    assert "$1.500 | $1.00–$2.00" in text and "5/6" in text
