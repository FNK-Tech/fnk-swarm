from __future__ import annotations

import pytest

from fnk_swarm.core.i18n import LANGUAGES
from fnk_swarm.styles.theme import TOKENS
from fnk_swarm.widgets.banner import (
    BADGE,
    FNK_BLOCK,
    ORANGE_CHARS,
    SIGNATURE,
    Banner,
    build_lockup,
    build_signature,
    language_row,
    message_chunks,
    row_width,
    styles,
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


def test_markup_uses_palette_and_current_accent():
    markup = to_markup(build_signature())
    assert f"[bold {TOKENS['text']}]◆[/]" in markup
    assert f"[{TOKENS['primary']}]━━━━[/]" in markup
    assert TOKENS["text"] == "#FFFFFF" and TOKENS["primary"] == "#FF9900"
    green = to_markup(build_signature(), styles("#00E58A"))
    assert "[#00E58A]━━━━[/]" in green and f"[bold {TOKENS['text']}]◆[/]" in green


def test_message_highlights_a_and_comma_keys():
    chunks = message_chunks("en")
    text = "".join(c for c, _ in chunks)
    assert text == "No agents running yet. Press 'a' to spin up an agent or ',' to open Settings."
    assert [c for c, s in chunks if s == "key"] == ["'a'", "','"]
    for lang in LANGUAGES:
        assert [c for c, s in message_chunks(lang) if s == "key"] == ["'a'", "','"], lang


def test_wrap_measures_visual_width_for_cjk():
    lines = wrap_cells(message_chunks("ja"), 20)
    assert len(lines) > 1
    assert all(row_width(line) <= 20 for line in lines)
    assert "".join(ch for line in lines for ch, _ in line).replace(" ", "") == \
        "".join(c for c, _ in message_chunks("ja")).replace(" ", "")
    styles = {s for line in lines for ch, s in line if ch in "'a,"}
    assert styles == {"key"} or "key" in styles


def test_language_selector_full_and_compact():
    full = "".join(ch for ch, _ in language_row("zh", compact=False))
    assert full.startswith("EN • PT • ES • FR • DE • RU • 中文 • 日本語 • 한국어  ")
    assert full.endswith("（按 'l' 切换）")
    active = "".join(ch for ch, s in language_row("zh", compact=False) if s == "lang-active")
    assert active == "中文"
    compact = "".join(ch for ch, _ in language_row("ko", compact=True))
    assert compact == "[ 한국어 ] ('l'로 전환)"
    assert "".join(ch for ch, _ in language_row("en", compact=True)) == "[ EN ] ('l' to switch)"


@pytest.mark.parametrize(
    "size,tier",
    [((130, 40), "full"), ((40, 24), "full"), ((80, 16), "compact"), ((33, 30), "full"),
     ((32, 30), "minimal"), ((100, 12), "minimal")],
)
def test_tier_thresholds(size, tier):
    chosen, rows = Banner().choose(*size)
    assert chosen == tier, [plain([r]) for r in rows]
    assert all(row_width(row) <= size[0] - 4 for row in rows) or tier == "minimal"
    if tier != "minimal":
        assert len(rows) <= size[1]
        assert SIGNATURE in plain(rows)
        assert FNK_BLOCK[0] in plain(rows)
    if tier == "full":
        assert BADGE[1].strip() in plain(rows)


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("width", [130, 90, 60, 44, 30, 20])
def test_banner_rows_never_exceed_width(lang, width):
    for compact_screen in (False, True):
        _, rows = Banner().choose(width, 40, lang, compact_screen)
        assert all(row_width(row) <= max(width - 4, 2) for row in rows), (lang, width)


def test_compact_screen_forces_compact_selector():
    banner = Banner()
    _, rows = banner.choose(130, 40, "ja", compact_screen=True)
    assert banner.language_compact
    assert "[ 日本語 ]" in plain(rows)
    _, rows = banner.choose(130, 40, "ja", compact_screen=False)
    assert not banner.language_compact and "EN • PT" in plain(rows)
