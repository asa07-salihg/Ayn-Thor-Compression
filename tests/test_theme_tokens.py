"""Every colour the windows ask for by name has to be in both themes."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parents[1] / "src" / "aynthor" / "ui"
THEME = UI / "theme.py"

_CALL = re.compile(r'theme\.(?:color|token)\(\s*"(\w+)"')
_TERNARY = re.compile(r'theme\.(?:color|token)\(\s*"(\w+)"\s+if\s+.+?\s+else\s+"(\w+)"')
_DEFINED = re.compile(r'"(\w+)":\s*"#')


def defined_tokens() -> set[str]:
    text = THEME.read_text(encoding="utf-8")
    light = text[text.index("_LIGHT = {"):text.index("_DARK = {")]
    dark = text[text.index("_DARK = {"):text.index("FONT = ")]
    names = set(_DEFINED.findall(light)) & set(_DEFINED.findall(dark))
    # Added when the theme is applied.
    return names | {"accent", "accentText", "accentHover", "accentPress", "accentDeep"}


def used_tokens() -> dict[str, list[str]]:
    """Colour names and the files they're used in."""
    used: dict[str, list[str]] = {}
    for path in sorted(UI.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        names = set(_CALL.findall(text))
        for first, second in _TERNARY.findall(text):
            names.update((first, second))
        for name in names:
            used.setdefault(name, []).append(path.name)
    return used


def test_light_and_dark_define_the_same_tokens():
    text = THEME.read_text(encoding="utf-8")
    light = set(_DEFINED.findall(text[text.index("_LIGHT = {"):text.index("_DARK = {")]))
    dark = set(_DEFINED.findall(text[text.index("_DARK = {"):text.index("FONT = ")]))
    assert light == dark


def test_every_token_asked_for_by_name_exists():
    available = defined_tokens()
    unknown = {name: files for name, files in used_tokens().items() if name not in available}
    assert unknown == {}, (
        f"unknown theme tokens: {unknown}\navailable: {sorted(available)}")


def test_every_token_in_the_stylesheet_exists():
    text = THEME.read_text(encoding="utf-8")
    sheet = text[text.index('_QSS = """'):text.index('def _shift(')]
    placeholders = set(re.findall(r"\{(\w+)\}", sheet))
    supplied = defined_tokens() | {
        "font", "mono", "rControl", "rCard", "rInner", "chevron", "check",
    }
    assert placeholders - supplied == set()


@pytest.mark.parametrize("required", ["text", "ok", "warn", "error", "accent"])
def test_the_tokens_other_modules_rely_on_are_present(required):
    assert required in defined_tokens()
