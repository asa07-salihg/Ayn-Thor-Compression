"""ES-DE folder names, and finding the ROMs folder on a card.

https://github.com/retrogamecorps/ES-DE-Directories
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# Platform -> folder names. The first one is used on an empty card.
ESDE_PLATFORM_FOLDERS: dict[str, tuple[str, ...]] = {
    "psx": ("psx",),
    "ps2": ("ps2",),
    "psp": ("psp",),
    "dreamcast": ("dreamcast",),
    "gc": ("gc",),
    "wii": ("wii",),
    "n3ds": ("n3ds",),
    "switch": ("switch",),
    "snes": ("snes", "sfc", "snesna"),
    "gba": ("gba",),
    "megadrive": ("megadrive", "genesis", "megadrivejp"),
    "gb": ("gb",),
    "gbc": ("gbc",),
    "fbneo": ("fbneo", "fba"),
    "mame": ("mame", "mame-advmame"),
    "arcade": ("arcade", "neogeo", "cps", "cps1", "cps2", "cps3",
               "consolearcade", "pcarcade"),
    "saturn": ("saturn", "saturnjp"),
    "segacd": ("segacd", "megacd", "megacdjp"),
    "pcenginecd": ("pcenginecd", "tg-cd"),
    "neogeocd": ("neogeocd", "neogeocdjp"),
    "3do": ("3do",),
    "pcfx": ("pcfx",),
    "mastersystem": ("mastersystem", "mark3"),
    "gamegear": ("gamegear",),
    "sega32x": ("sega32x", "sega32xjp", "sega32xna"),
    "pcengine": ("pcengine", "tg16", "supergrafx"),
    "sg-1000": ("sg-1000",),
    "n64": ("n64",),
    "nds": ("nds",),
    "wiiu": ("wiiu",),
    "windows": ("windows", "ports", "pc"),
    "steam": ("steam",),
}

# Folder name -> platform. Main names are added first, because `mame` is also listed under
# `fbneo`.
FOLDER_TO_PLATFORM: dict[str, str] = {}
for _platform, _folders in ESDE_PLATFORM_FOLDERS.items():
    FOLDER_TO_PLATFORM[_folders[0]] = _platform
for _platform, _folders in ESDE_PLATFORM_FOLDERS.items():
    for _folder in _folders[1:]:
        FOLDER_TO_PLATFORM.setdefault(_folder, _platform)


# Names for platforms without a preset.
PLATFORM_LABELS: dict[str, str] = {
    "n64": "Nintendo 64",
    "windows": "Windows",
    "steam": "Steam",
}

PLATFORM_MENU_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Sony", ("psx", "ps2", "psp")),
    ("Nintendo", ("gb", "gbc", "gba", "snes", "n64", "nds", "gc", "wii", "wiiu",
                  "n3ds", "switch")),
    ("Sega", ("sg-1000", "mastersystem", "megadrive", "gamegear", "sega32x",
              "segacd", "saturn", "dreamcast")),
    ("NEC", ("pcengine", "pcenginecd", "pcfx")),
    ("Arcade", ("fbneo", "mame", "arcade", "neogeocd")),
    ("Other", ("3do", "windows", "steam")),
)


def is_platform_folder(path: Path) -> bool:
    return path.name.lower() in FOLDER_TO_PLATFORM


def platform_from_path(path: Path) -> str:
    """Platform of a file, from the nearest folder with a known name.

    Starting at the file matters: `D:/Steam/ROMs/ps2/Game.iso` is a PS2 game.
    """
    for part in reversed(path.parts):
        mapped = FOLDER_TO_PLATFORM.get(part.lower())
        if mapped:
            return mapped
    return ""

COMPRESSIBLE_PLATFORMS: frozenset[str] = frozenset({
    "psx", "ps2", "psp", "dreamcast", "gc", "wii", "n3ds", "switch",
    "snes", "gba", "megadrive", "gb", "gbc", "fbneo", "mame", "arcade", "wiiu",
    "saturn", "segacd", "pcenginecd", "neogeocd", "3do", "pcfx",
    "mastersystem", "gamegear", "sega32x", "pcengine", "sg-1000",
})


def usable_pc_folder(text: str) -> str:
    """The saved folder if it's a real path, or an empty string.

    Older versions could save a shell id (`::{...}`) here for a handheld.
    """
    if not text or text.startswith("::"):
        return ""
    return text


def resolve_roms_root(selected: Path) -> Path:
    """Accept the card itself, its ROMs folder, or a folder with psx, snes and so on."""
    selected = selected.resolve()
    if selected.name.lower() == "roms":
        return selected
    for child in ("ROMs", "roms"):
        candidate = selected / child
        if candidate.is_dir():
            return candidate
    if any((selected / f).is_dir() for f in ("psx", "switch", "gc", "snes")):
        return selected
    return selected


def search_dirs(roms_root: Path, platform: str) -> list[Path]:
    """Existing folders to search for a platform's games."""
    root = resolve_roms_root(roms_root)
    folders = ESDE_PLATFORM_FOLDERS.get(platform, (platform,))
    dirs: list[Path] = []
    seen: set[Path] = set()
    for name in folders:
        for candidate in (root / name, roms_root / name):
            if not candidate.is_dir():
                continue
            # Compare resolved paths, or the same folder can be listed twice.
            try:
                key = candidate.resolve()
            except OSError:
                key = candidate
            if key in seen:
                continue
            seen.add(key)
            dirs.append(candidate)
    return dirs


@dataclass(frozen=True)
class FolderAudit:
    roms_root: Path
    found: dict[str, list[str]]      # platform -> the folders that exist
    missing: dict[str, list[str]]    # platform -> the folders that would do


def audit_folders(roms_root: Path, platforms: set[str] | None = None) -> FolderAudit:
    """Which platform folders exist on the card."""
    root = resolve_roms_root(roms_root)
    check = platforms or COMPRESSIBLE_PLATFORMS
    found: dict[str, list[str]] = {}
    missing: dict[str, list[str]] = {}
    for platform in sorted(check):
        candidates = ESDE_PLATFORM_FOLDERS.get(platform, (platform,))
        existing = [f for f in candidates if (root / f).is_dir()]
        if existing:
            found[platform] = existing
        else:
            missing[platform] = list(candidates)
    return FolderAudit(root, found, missing)
