from __future__ import annotations

import re

from fnk_swarm.styles import MAIN_CSS, TOKENS

_VAR = re.compile(r"^\$([\w-]+):\s*(#[0-9A-Fa-f]{6});", re.M)
_HEX = re.compile(r"#[0-9A-Fa-f]{6}\b")


def test_tcss_variables_match_theme_tokens():
    declared = {name: value.upper() for name, value in _VAR.findall(MAIN_CSS.read_text())}
    assert declared == {k: v.upper() for k, v in TOKENS.items()}


def test_no_hex_outside_variable_block():
    body = _VAR.sub("", MAIN_CSS.read_text())
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    assert not _HEX.findall(body)


def test_palette_is_orange_white_black_only():
    allowed = {"#080A0E", "#0D1017", "#17191D", "#24272C", "#FF9900", "#CC7A00", "#FFFFFF", "#E6EDF3", "#8B949E"}
    assert {v.upper() for v in TOKENS.values()} <= allowed
