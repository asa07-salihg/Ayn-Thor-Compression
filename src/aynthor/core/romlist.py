"""Read a text list of games and find each one on disk.

File names carry region tags and revisions, so titles are matched by their keywords. A
Switch game brings its update and DLC along.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from aynthor.core.esde import FOLDER_TO_PLATFORM, search_dirs
from aynthor.core.formats import known_extensions
from aynthor.core.models import CompressionFormat
from aynthor.core.output import is_game_folder
from aynthor.core.presets import PRESETS, SKIP_PLATFORMS, PresetTable
from aynthor.core.switch import (
    SWITCH_EXTENSIONS,
    detect_content_type,
    normalize_game_name,
    sort_switch_files,
    title_family,
)
from aynthor.core.unpack import rom_files

# Chrono Cross -> psx -> CHD
_ARROW_LINE = re.compile(r"^\s*(.+?)\s*->\s*(\S+)\s*->\s*(\S+)\s*$")

# Headings and box drawing.
_IGNORED_PREFIXES = ("=", "#", ">", "\u2550", "\u2554", "\u2560", "\u255a", "\u2551")

# Header cells, in English and Turkish.
_TABLE_HEADINGS = {
    "game", "title", "folder", "format", "system", "platform",
    "oyun", "klasor", "klas\u00f6r", "bi\u00e7im",
}


@dataclass
class ListEntry:
    game: str
    platform: str
    target_format: str
    line_no: int


def _parse_arrow_line(line: str) -> tuple[str, str, str] | None:
    match = _ARROW_LINE.match(line)
    if not match:
        return None
    return match.group(1).strip(), match.group(2).strip(), match.group(3).strip()


def _parse_table_row(line: str) -> tuple[str, str, str] | None:
    """Read `| Game | folder | FORMAT |` and ignore other columns."""
    if not line.startswith("|"):
        return None
    cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
    if len(cells) < 3:
        return None
    game, platform, target = cells[0], cells[1], cells[2]
    if not game or not platform or not target:
        return None
    if game.lower() in _TABLE_HEADINGS or set(game) <= set("- :"):
        return None
    # More than one word here means the table isn't a game list.
    if len(platform.split()) != 1:
        return None
    return game, platform, target


def _read_text(path: Path) -> str:
    """Read UTF-8 with or without a BOM, or UTF-16. Notepad saves all three."""
    data = path.read_bytes()
    for bom, encoding in (
        (b"\xff\xfe\x00\x00", "utf-32"),
        (b"\x00\x00\xfe\xff", "utf-32"),
        (b"\xff\xfe", "utf-16"),
        (b"\xfe\xff", "utf-16"),
    ):
        if data.startswith(bom):
            return data.decode(encoding, errors="replace")
    return data.decode("utf-8-sig", errors="replace")


def parse_list_file(path: Path) -> list[ListEntry]:
    """Read a list file. Lines that aren't games are skipped."""
    entries: list[ListEntry] = []
    text = _read_text(path)

    for line_no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith(_IGNORED_PREFIXES):
            continue

        parsed = _parse_table_row(line) or _parse_arrow_line(line)
        if parsed is None:
            continue

        game, platform, target = parsed
        entries.append(ListEntry(game, platform.lower(), target.upper(), line_no))

    return entries


def summarize_list(entries: list[ListEntry]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for e in entries:
        counts[e.target_format] = counts.get(e.target_format, 0) + 1
    return counts


def _game_keywords(game_name: str) -> list[str]:
    """The words of a title that matter for matching."""
    clean = re.sub(r"[^\w\s\-'.&+:!#]", "", game_name).strip()
    words = re.split(r"[\s:/]+", clean)
    kept: list[str] = []
    for word in words:
        token = word.lower()
        # Numbers count, or "Persona 4" and "Persona 3" would be the same.
        if len(token) > 2 or token.isdigit() or re.fullmatch(r"[ivxlcdm]+", token):
            kept.append(token)
    return kept[:6]


def _tokens(name: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", name.lower()))


def _score_name(lowered_name: str, keywords: list[str]) -> int:
    words = _tokens(lowered_name)
    return sum(1 for keyword in keywords if keyword in words)


class RomIndex:
    """Files per platform, read from disk once per import."""

    def __init__(self, roms_root: Path) -> None:
        self.roms_root = roms_root
        self._by_platform: dict[str, list[tuple[Path, str]]] = {}

    def files(self, platform: str) -> list[tuple[Path, str]]:
        """(path, lowercase name) for each file of the platform."""
        cached = self._by_platform.get(platform)
        if cached is not None:
            return cached

        found: list[tuple[Path, str]] = []
        exts = known_extensions()
        raw: list[Path] = []
        for directory in search_dirs(self.roms_root, platform):
            for candidate in directory.rglob("*"):
                if candidate.is_file() and candidate.suffix.lower() in exts:
                    raw.append(candidate)
        # Leaves out the .bin files of a .cue.
        for candidate in rom_files(raw):
            found.append((candidate, candidate.stem.lower()))
        self._by_platform[platform] = found
        return found


def _find_best_match(index: RomIndex, platform: str, game_name: str) -> Path | None:
    keywords = _game_keywords(game_name)
    if not keywords:
        return None

    # Two keywords have to match, so "Mario Kart" doesn't find "Super Mario World". For a
    # title with a number all of them have to, so "Tekken 3" doesn't find "Tekken 2".
    numbered = any(word.isdigit() or re.fullmatch(r"[ivxlcdm]+", word) for word in keywords)
    required = len(keywords) if numbered else (2 if len(keywords) >= 2 else 1)

    best: Path | None = None
    best_score = 0
    best_extra = 10**9
    for candidate, lowered in index.files(platform):
        score = _score_name(lowered, keywords)
        extra = max(0, len(_tokens(lowered)) - score)
        if score > best_score or (score == best_score and extra < best_extra):
            best_score = score
            best_extra = extra
            best = candidate
    return best if best_score >= required else None


def _find_switch_rom_set(index: RomIndex, game_name: str) -> list[Path]:
    """The base game, its update and its DLC."""
    best = _find_best_match(index, "switch", game_name)
    if best is None:
        return []

    # In any other folder the files next to it can be different games.
    if is_game_folder(best.parent):
        siblings = [f for f in best.parent.iterdir()
                    if f.is_file() and f.suffix.lower() in SWITCH_EXTENSIONS]
        if siblings:
            return sort_switch_files(siblings)

    game_key = normalize_game_name(best)
    family = title_family(best)
    matches: list[Path] = []
    for candidate, _lowered in index.files("switch"):
        if candidate.suffix.lower() not in SWITCH_EXTENSIONS:
            continue
        same_name = normalize_game_name(candidate) == game_key
        same_family = bool(family) and title_family(candidate) == family
        if same_name or same_family:
            matches.append(candidate)

    return sort_switch_files(matches) if matches else [best]


def find_rom_files(
    roms_root: Path,
    platform: str,
    game_name: str,
    index: RomIndex | None = None,
) -> list[Path]:
    """Files for one list entry. Only Switch games can have several."""
    table = index if index is not None else RomIndex(roms_root)
    if platform == "switch":
        return _find_switch_rom_set(table, game_name)
    match = _find_best_match(table, platform, game_name)
    return [match] if match else []


@dataclass(frozen=True)
class QueuedEntry:
    path: Path
    platform: str
    format: CompressionFormat
    options: dict


def entries_to_queue(
    entries: list[ListEntry],
    roms_root: Path,
    presets: PresetTable | None = None,
) -> list[QueuedEntry]:
    """Find the files for every entry and add the platform's settings."""
    table = presets if presets is not None else PRESETS
    result: list[QueuedEntry] = []
    index = RomIndex(roms_root)

    for entry in entries:
        if entry.platform in SKIP_PLATFORMS or entry.target_format in {"-", "Z64"}:
            continue
        platform = FOLDER_TO_PLATFORM.get(entry.platform, entry.platform)
        preset = table.get(platform)
        if preset is None:
            continue

        for found in find_rom_files(roms_root, platform, entry.game, index):
            options = dict(preset.options)
            options["game_group"] = entry.game
            if platform == "switch":
                options["content_type"] = detect_content_type(found).value
            result.append(QueuedEntry(found, platform, preset.format, options))
    return result
