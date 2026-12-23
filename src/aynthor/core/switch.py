"""Tell Switch base games, updates and DLC apart, and find what belongs together.

https://switchbrew.org/wiki/Title_list
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from enum import Enum
from pathlib import Path

SWITCH_EXTENSIONS = frozenset({".nsp", ".xci", ".nsz", ".xcz"})

_TITLE_ID = re.compile(r"0100[0-9A-Fa-f]{12}", re.I)

# The bits that name the game. The rest is base, update or DLC.
_FAMILY_MASK = ~0x1FFF

# `[DLC]`, `(update)` or `[v1.2.0]`.
_BRACKETED_TAG = re.compile(r"[\[({]([^\[\](){}]*)[\])}]")

_UPDATE_WORD = re.compile(
    r"\b(update|upd|patch)\b|\bv\d+(?:\.\d+){1,3}\b|\b\d+\.\d+(?:\.\d+){1,2}\b",
    re.I,
)
_DLC_WORD = re.compile(
    r"\b(dlc|aoc|pack|expansion|freebie|costume|season\s+pass)\b|"
    r"\bset\s*(?:\d+|[a-z])\b",
    re.I,
)

# "Pack", "Set 1" or "DLC" at the end, with the word before it.
_TRAILING_JUNK = re.compile(
    r"\s+(?:"
    r"\S+\s+cover\s+set\s*(?:\d+|[a-z])|"
    r"\S+\s+set\s*(?:\d+|[a-z])|"
    r"\S+\s+pack|"
    r"(?:dlc|aoc|update|upd|patch|expansion|costume|freebie|"
    r"season\s+pass|base\s+game|base)"
    r")\b.*$",
    re.I,
)


class ContentType(str, Enum):
    BASE = "Base"
    UPDATE = "Update"
    DLC = "DLC"
    UNKNOWN = "?"


_CONTENT_ORDER = {
    ContentType.BASE: 0,
    ContentType.UPDATE: 1,
    ContentType.DLC: 2,
    ContentType.UNKNOWN: 3,
}


def is_switch_rom(path: Path) -> bool:
    return path.suffix.lower() in SWITCH_EXTENSIONS


def title_family(path: Path) -> str:
    """The part of the title id that a game shares with its updates and DLC.

    A base id ends in 000, its update is base + 0x800, and DLC starts at base + 0x1001. So
    `01007EF00011E000` and `01007EF00011F001` are the same game.
    """
    found = _TITLE_ID.search(path.stem)
    if not found:
        return ""
    return f"{int(found.group(), 16) & _FAMILY_MASK:016X}"


def _id_says_base(stem: str) -> bool:
    found = _TITLE_ID.search(stem)
    if found is None:
        return False
    return found.group().upper().endswith("000")


def _readable(name: str) -> str:
    """Turn `pack_dlc` into words."""
    name = re.sub(r"[_\-]+", " ", name)
    name = re.sub(r"[\[\](){}]+", " ", name)
    return re.sub(r"\s+", " ", name).strip(" .-_")


def detect_content_type(path: Path) -> ContentType:
    """Base, update or DLC.

    Tags in brackets come first, then the title id. The title itself is the last resort,
    because "The Jackbox Party Pack 8" is a game and not a DLC pack.
    """
    stem = path.stem
    tagged = " ".join(_readable(tag) for tag in _BRACKETED_TAG.findall(stem))
    if _UPDATE_WORD.search(tagged):
        return ContentType.UPDATE
    if _DLC_WORD.search(tagged):
        return ContentType.DLC

    tid = _TITLE_ID.search(stem)
    if tid:
        tid_val = tid.group().upper()
        if tid_val.endswith("800"):
            return ContentType.UPDATE
        if tid_val.endswith("000"):
            return ContentType.BASE
        return ContentType.DLC

    name = _readable(stem)
    if _UPDATE_WORD.search(name):
        return ContentType.UPDATE
    # A cartridge is always the base game.
    if path.suffix.lower() in {".xci", ".xcz"}:
        return ContentType.BASE
    if _DLC_WORD.search(name):
        return ContentType.DLC
    return ContentType.BASE


def normalize_game_name(path: Path) -> str:
    name = _readable(path.stem)
    name = _TITLE_ID.sub("", name)
    name = re.sub(r"^v\d*\s+", "", name, flags=re.I)
    name = re.sub(r"\bv\d+\b", "", name, flags=re.I)
    name = re.sub(r"\b\d+\.\d+(?:\.\d+)*\b", "", name)
    name = re.sub(r"\s+", " ", name).strip(" .-_")
    if not _id_says_base(path.stem):
        # Not for base games, or "The Jackbox Party Pack 8" becomes "The Jackbox".
        name = _TRAILING_JUNK.sub("", name).strip(" .-_")
    name = _drop_repeated_tail(name)
    return name or _readable(path.stem) or path.stem


def _drop_repeated_tail(name: str) -> str:
    """Remove a title that is repeated at the end of the name."""
    words = name.split()
    n = len(words)
    if n < 3:
        return name
    for size in range(n // 2, 0, -1):
        for start in range(0, n - 2 * size + 1):
            if words[start:start + size] == words[start + size:start + 2 * size]:
                return " ".join(words[: start + size] + words[start + 2 * size :])
    for size in range(min(n // 2, 8), 0, -1):
        prefix = words[:size]
        for start in range(size, n - size + 1):
            if words[start:start + size] == prefix:
                return " ".join(words[:start])
        for shorter in range(1, size):
            echo = words[:shorter]
            for start in range(size, n - shorter + 1):
                if words[start:start + shorter] == echo:
                    return " ".join(words[:start])
    return name


def titles_share_game(left: str, right: str) -> bool:
    """True if one title starts with the other."""
    a, b = left.strip(), right.strip()
    if not a or not b:
        return False
    al, bl = a.casefold(), b.casefold()
    return al == bl or al.startswith(bl + " ") or bl.startswith(al + " ")


def canonical_title(*names: str) -> str:
    """The shortest title that the other names start with."""
    cleaned = [n.strip() for n in names if n and n.strip()]
    if not cleaned:
        return ""
    return min(cleaned, key=len)


def sort_switch_files(files: list[Path]) -> list[Path]:
    return sorted(
        files,
        key=lambda p: (_CONTENT_ORDER.get(detect_content_type(p), 9), p.name.lower()),
    )


def content_warnings(types: Sequence[ContentType | str]) -> list[str]:
    labels = {t.value if isinstance(t, ContentType) else str(t) for t in types}
    warnings: list[str] = []
    if "Update" in labels and "Base" not in labels:
        warnings.append("Update without Base")
    if "DLC" in labels and "Base" not in labels:
        warnings.append("DLC without Base")
    return warnings


def summarize_group(types: list[ContentType]) -> str:
    counts: dict[str, int] = {}
    for ct in types:
        counts[ct.value] = counts.get(ct.value, 0) + 1
    parts = []
    for label in ("Base", "Update", "DLC", "?"):
        n = counts.get(label, 0)
        if n:
            parts.append(f"{n} {label}" if n > 1 else label)
    return " + ".join(parts)
