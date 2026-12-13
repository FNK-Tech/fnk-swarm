from __future__ import annotations

import re
from pathlib import Path

from fnk_swarm.styles import MAIN_CSS, TOKENS
from fnk_swarm.styles.theme import PALETTE

THEME_PY = Path(__file__).resolve().parents[1] / "src" / "fnk_swarm" / "styles" / "theme.py"
SRC = THEME_PY.parents[1]

SPEC = {
    "background": "#080A0E",
    "surface": "#0D1017",
    "primary": "#FF9900",
    "secondary": "#CC7A00",
    "text": "#FFFFFF",
    "text-soft": "#E6EDF3",
    "text-muted": "#8B949E",
}
ALLOWED = set(SPEC.values())

_VAR = re.compile(r"^\$([\w-]+):\s*(#[0-9A-Fa-f]{6});", re.M)
_HEX = re.compile(r"#[0-9A-Fa-f]{3,8}\b")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_palette_is_exactly_the_spec():
    assert {k: v.upper() for k, v in PALETTE.items()} == SPEC


def test_tcss_declares_spec_variables_at_top():
    css = read(MAIN_CSS)
    declared = {name: value.upper() for name, value in _VAR.findall(css)}
    assert declared == {k: v.upper() for k, v in TOKENS.items()}
    first_rule = css.index("{")
    for name, value in SPEC.items():
        assert css.index(f"${name}: {value};") < first_rule


def test_no_hex_outside_variable_block():
    body = _VAR.sub("", read(MAIN_CSS))
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    assert not _HEX.findall(body)


def test_no_foreign_hex_in_css_or_python_theme():
    for path in (MAIN_CSS, THEME_PY):
        found = {h.upper() for h in _HEX.findall(read(path))}
        assert found <= ALLOWED, f"{path.name}: {sorted(found - ALLOWED)}"


def test_no_foreign_hex_anywhere_in_source():
    for path in SRC.rglob("*"):
        if path.suffix in {".py", ".tcss"}:
            found = {h.upper() for h in _HEX.findall(read(path))}
            assert found <= ALLOWED, f"{path.relative_to(SRC)}: {sorted(found - ALLOWED)}"
