from __future__ import annotations

import pytest

from fnk_swarm.styles.theme import TOKENS
from fnk_swarm.widgets.banner import (
    BADGE,
    FNK_BLOCK,
    MESSAGE,
    ORANGE_CHARS,
    SIGNATURE,
    Banner,
    build_lockup,
    build_signature,
    to_markup,
    wrap_cells,
)

EXPECTED_ART = """\
          ╭───────╮
        ◢◤  ◆ FNK  ◥◣
          ╰───────╯

███████╗███╗   ██╗██╗  ██╗
██╔════╝████╗  ██║██║ ██╔╝
█████╗  ██╔██╗ ██║█████╔╝
██╔══╝  ██║╚██╗██║██╔═██╗
██║     ██║ ╚████║██║  ██╗
╚═╝     ╚═╝  ╚═══╝╚═╝  ╚═╝"""


def plain(rows) -> str:
    return "\n".join("".join(ch for ch, _ in row).rstrip() for row in rows)


def test_lockup_matches_spec_exactly():
    assert plain(build_lockup()) == EXPECTED_ART
    assert SIGNATURE == "━━━━◆   S  W  A  R  M   ◆━━━━"
    assert len({len(row) for row in build_lockup()}) == 1  # bloco alinhado


def test_blocks_and_diamond_white_bold_frame_orange():
    cells = [c for row in [*build_lockup(), build_signature()] for c in row]
    for ch, style in cells:
        if ch in "█◆" or ch.isalpha():
            assert style == "white", ch
        elif ch in ORANGE_CHARS:
            assert style == "orange", ch
        else:
            assert ch == " " and style == ""
    assert set("╔╗╚╝═║◢◣◤◥╭╮╰╯─━") <= {ch for ch, _ in cells}
    assert "░" not in plain(build_lockup()) and "▒" not in plain(build_lockup())


def test_markup_uses_palette_colors():
    markup = to_markup(build_signature())
    assert f"[bold {TOKENS['text']}]◆[/]" in markup
    assert f"[{TOKENS['primary']}]━━━━[/]" in markup
    assert TOKENS["text"] == "#FFFFFF" and TOKENS["primary"] == "#FF9900"


def test_message_keys_are_highlighted_and_wrap_keeps_styles():
    lines = wrap_cells(MESSAGE, 30)
    assert all(len(line) <= 30 for line in lines)
    text = " ".join("".join(ch for ch, _ in line) for line in lines)
    assert text == "No agents or chats running yet. Press 'n' for a new AI chat or 'a' to spin up an agent!"
    keys = ["".join(ch for ch, s in line if s == "key") for line in lines]
    assert "".join(keys) == "'n''a'"


@pytest.mark.parametrize(
    "size,tier",
    [((130, 40), "full"), ((40, 22), "full"), ((80, 15), "compact"), ((33, 30), "full"),
     ((32, 30), "minimal"), ((100, 10), "minimal")],
)
def test_tier_thresholds(size, tier):
    chosen, rows = Banner().choose(*size)
    assert chosen == tier
    if tier != "minimal":
        assert all(len(row) <= size[0] - 4 for row in rows)
        assert len(rows) <= size[1]
        assert SIGNATURE in plain(rows)
        assert FNK_BLOCK[0] in plain(rows)
    if tier == "full":
        assert BADGE[1].strip() in plain(rows)
