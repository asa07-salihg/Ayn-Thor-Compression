"""Which format and settings each platform gets.

An `.iso`, `.zip`, `.chd` or `.bin` can belong to several consoles, so for those the folder
decides: `ROMs/gc/game.iso` becomes RVZ and `ROMs/ps2/game.iso` becomes CHD.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from aynthor.core.esde import FOLDER_TO_PLATFORM, PLATFORM_LABELS, platform_from_path
from aynthor.core.formats import FORMAT_CATALOG, detect_format
from aynthor.core.models import CompressionFormat


@dataclass
class Preset:
    platform: str
    label: str          # what a person calls that system
    format: CompressionFormat
    options: dict = field(default_factory=dict)
    note: str = ""      # why these settings, when the reason is not obvious

    def copy(self) -> Preset:
        return Preset(self.platform, self.label, self.format,
                      copy.deepcopy(self.options), self.note)


_CD = {"chd_type": "createcd", "codecs": ["zlib"], "hunk_size": 0}
_DVD = {"chd_type": "createdvd", "codecs": ["zlib"], "hunk_size": 2048}
_DOLPHIN = {"out_fmt": "rvz", "codec": "zstd", "level": 5, "block_size": 131072}
_7Z = {"archive_type": "7z", "level": 9}
_ZIP = {"archive_type": "zip", "level": 9}

_CHD, _RVZ = CompressionFormat.CHD, CompressionFormat.RVZ
_ARCHIVE = CompressionFormat.SEVEN_ZIP

# In the order the settings page shows them.
_BUILT_IN: tuple[Preset, ...] = (
    Preset("psx", "PlayStation", _CHD, {**_CD, "chd_type": "auto"}),
    Preset("ps2", "PlayStation 2", _CHD, _DVD,
           note="NetherSX2 needs these settings."),
    Preset("psp", "PSP", _CHD, _DVD,
           note="CSO makes slightly smaller files."),
    Preset("dreamcast", "Dreamcast", _CHD, _CD),
    Preset("saturn", "Sega Saturn", _CHD, _CD),
    Preset("segacd", "Sega CD / Mega CD", _CHD, _CD),
    Preset("pcenginecd", "PC Engine CD", _CHD, _CD),
    Preset("neogeocd", "Neo Geo CD", _CHD, _CD),
    Preset("3do", "3DO", _CHD, _CD),
    Preset("pcfx", "PC-FX", _CHD, _CD),
    Preset("gc", "GameCube", _RVZ, _DOLPHIN, note="Dolphin's own defaults."),
    Preset("wii", "Wii", _RVZ, _DOLPHIN, note="Dolphin's own defaults."),
    Preset("wiiu", "Wii U", CompressionFormat.WUA, {"level": 0}),
    Preset("n3ds", "Nintendo 3DS", CompressionFormat.Z3DS,
           note="Run Decrypt 3DS first. Encrypted games don't compress."),
    Preset("nds", "Nintendo DS", CompressionFormat.NDS_TRIM,
           note="melonDS can't read archives, so the games are only trimmed."),
    Preset("switch", "Nintendo Switch", CompressionFormat.NSZ,
           {"level": 18, "comp_mode": "auto"}, note="Needs your own prod.keys."),
    Preset("snes", "SNES", _ARCHIVE, _7Z),
    Preset("megadrive", "Mega Drive", _ARCHIVE, _7Z),
    Preset("gba", "Game Boy Advance", _ARCHIVE, _7Z),
    Preset("gb", "Game Boy", _ARCHIVE, _7Z),
    Preset("gbc", "Game Boy Color", _ARCHIVE, _7Z),
    Preset("mastersystem", "Master System", _ARCHIVE, _7Z),
    Preset("gamegear", "Game Gear", _ARCHIVE, _7Z),
    Preset("sega32x", "Sega 32X", _ARCHIVE, _7Z),
    Preset("pcengine", "PC Engine / TG-16", _ARCHIVE, _7Z,
           note="For HuCard games. CD games go in pcenginecd and become CHD."),
    Preset("sg-1000", "SG-1000", _ARCHIVE, _7Z),
    Preset("fbneo", "Arcade (FBNeo)", _ARCHIVE, _ZIP, note="FBNeo can't open a 7z."),
    Preset("mame", "Arcade (MAME)", _ARCHIVE, _ZIP, note="MAME can't open a 7z."),
    Preset("arcade", "Arcade / Neo Geo / CPS", _ARCHIVE, _ZIP,
           note="For ES-DE's arcade, neogeo and cps folders. These cores can't open a 7z."),
)


class PresetTable:
    """The presets in use, next to the built-in ones so any of them can be reset."""

    def __init__(self, presets: tuple[Preset, ...] = _BUILT_IN) -> None:
        self._defaults = {p.platform: p.copy() for p in presets}
        self._current = {p.platform: p.copy() for p in presets}

    def __iter__(self) -> Iterator[Preset]:
        return iter(self._current.values())

    def __contains__(self, platform: object) -> bool:
        return platform in self._current

    def __len__(self) -> int:
        return len(self._current)

    def get(self, platform: str) -> Preset | None:
        return self._current.get(platform)

    def default(self, platform: str) -> Preset | None:
        return self._defaults.get(platform)

    def is_modified(self, platform: str) -> bool:
        current, original = self._current.get(platform), self._defaults.get(platform)
        if current is None or original is None:
            return False
        return (current.format, current.options) != (original.format, original.options)

    def set_format(self, platform: str, fmt: CompressionFormat) -> None:
        preset = self._current.get(platform)
        if preset is None:
            return
        if preset.format != fmt:
            # They belong to the old format's tool.
            preset.options = {}
        preset.format = fmt

    def set_options(self, platform: str, options: dict) -> None:
        preset = self._current.get(platform)
        if preset is not None:
            preset.options = copy.deepcopy(options)

    def reset(self, platform: str | None = None) -> None:
        if platform is None:
            self._current = {k: v.copy() for k, v in self._defaults.items()}
        elif platform in self._defaults:
            self._current[platform] = self._defaults[platform].copy()

    def overrides(self) -> dict[str, dict]:
        """The changed presets, for saving."""
        changed: dict[str, dict] = {}
        for platform, preset in self._current.items():
            if self.is_modified(platform):
                changed[platform] = {
                    "format": preset.format.value,
                    "options": copy.deepcopy(preset.options),
                }
        return changed

    def apply_overrides(self, stored: dict[str, dict]) -> None:
        """Load saved changes and ignore any that can't be read."""
        for platform, entry in (stored or {}).items():
            preset = self._current.get(platform)
            if preset is None or not isinstance(entry, dict):
                continue
            try:
                preset.format = CompressionFormat(entry.get("format", preset.format.value))
            except ValueError:
                continue
            options = entry.get("options")
            if isinstance(options, dict):
                preset.options = copy.deepcopy(options)


# The table the app uses. Tests pass their own.
PRESETS = PresetTable()


EXT_TO_PLATFORM: dict[str, str] = {
    ".cue": "psx", ".bin": "psx", ".img": "psx", ".chd": "psx",
    ".iso": "ps2",  # refined below from the folder it sits in
    ".gdi": "dreamcast",
    ".cso": "psp", ".zso": "psp", ".dax": "psp",
    ".wbfs": "wii", ".rvz": "gc", ".wia": "gc", ".gcz": "gc",
    ".cci": "n3ds", ".cia": "n3ds", ".3ds": "n3ds", ".cxi": "n3ds", ".3dsx": "n3ds",
    ".zcci": "n3ds", ".zcia": "n3ds", ".zcxi": "n3ds", ".z3ds": "n3ds", ".z3dsx": "n3ds",
    ".nds": "nds",
    ".nsp": "switch", ".xci": "switch", ".nsz": "switch", ".xcz": "switch",
    ".sfc": "snes", ".smc": "snes", ".7z": "snes",
    ".gba": "gba",
    ".md": "megadrive", ".gen": "megadrive", ".smd": "megadrive",
    ".gb": "gb", ".gbc": "gbc",
    ".sms": "mastersystem", ".gg": "gamegear", ".pce": "pcengine",
    ".32x": "sega32x", ".sg": "sg-1000",
    ".zip": "fbneo",
    ".wud": "wiiu", ".wux": "wiiu", ".wua": "wiiu",
}

# Emulators read .z64 directly.
SKIP_EXTENSIONS = {".n64", ".v64", ".z64"}
SKIP_PLATFORMS = {"windows", "steam"}

# Extensions that don't say which console a file is for. `.bin` can be a CD track or a Mega
# Drive cartridge, for example.
_FOLDER_WINS = {".iso", ".cue", ".bin", ".img", ".chd", ".gdi", ".zip", ".7z"}


@dataclass(frozen=True)
class DetectResult:
    format: CompressionFormat | None
    platform: str | None
    tool_options: dict
    skip: bool = False
    skip_reason: str = ""


def platform_label(platform: str) -> str:
    """The console's name, such as PlayStation for `psx`."""
    preset = PRESETS.get(platform)
    return preset.label if preset is not None else PLATFORM_LABELS.get(platform, platform)


def _format_that_reverses(extension: str) -> CompressionFormat | None:
    for info in FORMAT_CATALOG:
        if extension in info.reverse_on:
            return info.format
    return None


def _unknown_folder_under_roms(path: Path) -> bool:
    """True for a folder like `ROMs/xbox` that the app doesn't know. Guessing from the
    extension would file those games under the wrong console.
    """
    parent = path.parent.name.casefold()
    if not parent or parent in FOLDER_TO_PLATFORM:
        return False
    return path.parent.parent.name.casefold() in {"roms", "rom"}


def _iso_words(path: Path) -> str:
    """Words in the folder names, so `Wii ISOs/Game.iso` counts as Wii."""
    for part in path.parts:
        lowered = part.casefold()
        if re.search(r"\bwii\s*u\b", lowered):
            return "wiiu"
        for candidate in ("wii", "gc", "psp", "ps2"):
            if re.search(rf"\b{candidate}\b", lowered):
                return candidate
    return ""


def _platform_for_container(path: Path, extension: str) -> str:
    """Platform from the folder, or a guess from the extension."""
    folder = platform_from_path(path)
    if folder:
        return folder
    if extension == ".iso":
        named = _iso_words(path)
        if named:
            return named
    if _unknown_folder_under_roms(path):
        return ""
    return EXT_TO_PLATFORM.get(extension, "")


def detect_platform_format(path: Path, presets: PresetTable | None = None) -> DetectResult:
    table = presets if presets is not None else PRESETS
    extension = path.suffix.lower()

    if extension in SKIP_EXTENSIONS:
        return DetectResult(
            None, "n64", {}, skip=True,
            skip_reason="N64 games stay as they are, because emulators read .z64 directly")

    if extension in _FOLDER_WINS:
        platform = _platform_for_container(path, extension)
    elif _unknown_folder_under_roms(path):
        platform = ""
    else:
        platform = EXT_TO_PLATFORM.get(extension, "")

    preset = table.get(platform) if platform else None

    already = _format_that_reverses(extension)
    if already is not None and (preset is None or preset.format is not already):
        # Already compressed, but not in this platform's format. A `.cso` can't go to
        # chdman, so offer to open it instead.
        return DetectResult(already, platform, {})

    if preset is not None:
        return DetectResult(preset.format, platform, copy.deepcopy(preset.options))

    info = detect_format(path)
    if info:
        return DetectResult(info.format, None, {})
    return DetectResult(None, None, {}, skip=True,
                        skip_reason="the app can't convert this kind of file")
