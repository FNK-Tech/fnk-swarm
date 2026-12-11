from __future__ import annotations

import pytest

from fnk_swarm.widgets.banner import (
    COMPACT_MIN,
    FULL_MIN,
    MESSAGE,
    SIGNATURE,
    Banner,
    build_lockup,
    build_signature,
    build_slim,
    grid_width,
    wrap_cells,
)


def plain(rows) -> str:
    return "\n".join("".join(ch for ch, _ in row) for row in rows)


@pytest.mark.parametrize("builder", [build_lockup, build_slim])
def test_art_rows_have_equal_width(builder):
    assert len({len(row) for row in builder()}) == 1


def test_lockup_is_white_fill_with_solid_orange_extrusion():
    grid = build_lockup()
    styles = {style for row in grid for _, style in row}
    assert styles == {"", "fill", "extrude"}
    chars = {ch for row in grid for ch, _ in row}
    assert "░" not in chars and "▒" not in chars
    for row in grid:
        for ch, style in row:
            if style == "fill":
                assert ch == "█"
            if style == "extrude":
                assert ch in "█▀"
    # extrusão fica à direita/abaixo: a última linha e a última coluna só têm laranja.
    assert {s for _, s in grid[-1]} <= {"", "extrude"}
    assert {row[-1][1] for row in grid} <= {"", "extrude"}


def test_signature_text_and_colors():
    row = build_signature()
    assert "".join(ch for ch, _ in row) == SIGNATURE == "━━━◆  S  W  A  R  M  ◆━━━"
    assert {s for ch, s in row if ch.isalpha()} == {"signature"}
    assert {s for ch, s in row if ch in "━◆"} == {"rule"}


def test_message_keys_are_highlighted_and_wrap_keeps_styles():
    lines = wrap_cells(MESSAGE, 30)
    assert all(len(line) <= 30 for line in lines)
    text = " ".join("".join(ch for ch, _ in line) for line in lines)
    assert text == "No agents or chats running yet. Press 'n' for a new AI chat or 'a' to spin up an agent!"
    keys = ["".join(ch for ch, s in line if s == "key") for line in lines]
    assert "".join(keys) == "'n''a'"


@pytest.mark.parametrize(
    "size,tier",
    [(FULL_MIN, "full"), ((200, 60), "full"), ((FULL_MIN[0] - 1, 40), "compact"),
     (COMPACT_MIN, "compact"), ((COMPACT_MIN[0] - 1, 40), "minimal"), ((100, COMPACT_MIN[1] - 1), "minimal")],
)
def test_tier_thresholds(size, tier):
    chosen, rows = Banner().choose(*size)
    assert chosen == tier
    assert "░" not in plain(rows)
    if tier != "minimal":
        assert all(len(row) <= size[0] - 4 for row in rows)
        assert len(rows) <= size[1]
        assert SIGNATURE in plain(rows)


def test_full_art_fits_full_threshold():
    assert grid_width(build_lockup()) <= FULL_MIN[0] - 4
