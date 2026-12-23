"""Work out where a converted file goes.

With game folders on, a card looks like this:

    ROMs/psx/Final Fantasy VIII.chd/Final Fantasy VIII.chd
    ROMs/psx/Final Fantasy VIII.chd/Final Fantasy VIII (Disc 2).chd
    ROMs/switch/Mario Kart 8 Deluxe.nsp/Mario Kart 8 Deluxe.nsp
    ROMs/switch/Mario Kart 8 Deluxe.nsp/sxs-mk8u_v1376256.nsp

ES-DE shows a folder like that as one game and starts the file inside that has the folder's
name ("Directories interpreted as files" in its user guide):
https://gitlab.com/es-de/emulationstation-de/-/blob/master/USERGUIDE.md
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path, PurePosixPath

from aynthor.core import esde
from aynthor.core.device.deliver import staging_root
from aynthor.core.esde import ESDE_PLATFORM_FOLDERS, FOLDER_TO_PLATFORM, usable_pc_folder
from aynthor.core.formats import known_extensions, suggest_output_path
from aynthor.core.models import CompressionFormat, ConversionMode
from aynthor.core.settings import FormatSettings

# `(Disc 2)`, `(CD 3)`, `[Disc 2]`, `(Side A)`, `(Disc 1 of 3)`.
_DISC_TAG = re.compile(
    r"\s*[\(\[](?:disc|disk|cd|side)\s*([0-9]+|[a-z])\b[^\)\]]*[\)\]]", re.IGNORECASE)

# `.m3u` is a playlist, so it isn't in the format list, but `Game.m3u/` is still a game
# folder.
_GAME_FOLDER_EXTRAS = frozenset({".m3u"})

# A folder called `Disc 2` or `CD 1`.
_DISC_FOLDER = re.compile(r"^\s*(?:disc|disk|cd)\s*([0-9]+|[a-z])\s*$", re.IGNORECASE)

_FORBIDDEN_IN_NAME = frozenset('/\\:*?"<>|') | {chr(c) for c in range(32)}

# Windows opens these as devices, whatever the extension.
_RESERVED_ON_WINDOWS = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)

_MAX_NAME = 120


def output_for(
    path: Path,
    fmt: CompressionFormat | None,
    mode: ConversionMode,
    settings: FormatSettings,
    options: dict | None = None,
    platform: str = "",
    member: str = "",
) -> Path:
    """Full path of the file a row will write.

    `member` is the ROM inside `path` when `path` is an archive.
    """
    if fmt is None:
        return path
    source = path.parent / member_name(member) if member else path
    suggested = suggest_output_path(source, fmt, mode, options)

    base = _destination(settings, platform, path)
    options = options or {}
    forced = str(options.get("game_folder", ""))
    if (forced or settings.game_folders) and _wants_game_folder(fmt, mode):
        if forced:
            # Updates and DLC keep the base game's folder even if its extension differs, and
            # so does anything going into a folder that is already on the card.
            content = str(options.get("content_type", "")).lower()
            keep_name = bool(options.get("disk_anchor")) or content in (
                "update", "dlc")
            folder = forced if keep_name else aligned_folder(forced, suggested.name)
            name = file_name_in_folder(folder, suggested.name, options)
            return (base or system_folder_of(source)) / folder / name
        folder, name = game_folder_layout(suggested.name, options)
        return (base or system_folder_of(source)) / folder / name
    if base:
        return base / suggested.name
    return suggested


def member_name(member: str) -> str:
    """File name to use for a ROM from an archive.

    `Disc 1/Game.iso` and `Disc 2/Game.iso` would both become `Game.chd`, so the disc folder
    is added to the name.
    """
    parts = PurePosixPath(member.replace("\\", "/")).parts
    if not parts:
        return member
    name = parts[-1]
    if len(parts) < 2 or _DISC_TAG.search(Path(name).stem):
        return name
    found = _DISC_FOLDER.match(parts[-2])
    if not found:
        return name
    leaf = Path(name)
    return f"{leaf.stem} (Disc {found.group(1)}){leaf.suffix}"


def aligned_folder(folder: str, output_name: str) -> str:
    """The game folder with the extension of the file that will be written.

    ES-DE can't start `Game.nsp/Game.nsz`.
    """
    stem = Path(folder).stem
    suffix = Path(output_name).suffix or Path(folder).suffix
    group = safe_folder_name(stem) or stem
    return f"{group}{suffix}"


def file_name_in_folder(
    folder: str, output_name: str, options: dict | None = None,
) -> str:
    """The main file takes the folder's name. The others keep their own."""
    if _keeps_own_name(output_name, options):
        return output_name
    return folder


def _is_first_disc(disc: str) -> bool:
    """True for 1, 01 and A."""
    if disc in ("", "a"):
        return True
    return disc.isdigit() and int(disc) == 1


def _keeps_own_name(output_name: str, options: dict | None) -> bool:
    options = options or {}
    if options.get("keep_name"):
        # The folder already has its main file, so this one keeps its own name.
        return True
    content = str(options.get("content_type", "")).lower()
    if content in ("update", "dlc"):
        return True
    tag = _DISC_TAG.search(Path(output_name).stem)
    disc = tag.group(1).lower() if tag else ""
    return not _is_first_disc(disc)


def _wants_game_folder(fmt: CompressionFormat, mode: ConversionMode) -> bool:
    # An unzipped archive is already a folder.
    return not (fmt == CompressionFormat.SEVEN_ZIP and mode == ConversionMode.DECOMPRESS)


def strip_disc_tag(name: str) -> str:
    """The title without `(Disc 2)` and the like.

    Only known ROM extensions are cut off. `Path.stem` would turn "New Super Mario Bros. U
    Deluxe" into "New Super Mario Bros".
    """
    text = Path(name)
    stem = text.stem if text.suffix.lower() in _game_folder_suffixes() else name
    return _DISC_TAG.sub("", stem).strip()


def game_folder_layout(output_name: str, options: dict | None = None) -> tuple[str, str]:
    """Folder and file name for one output.

    A single file, disc 1 or a Switch base game is named after the folder. Other discs,
    updates and DLC keep their own names next to it.
    """
    options = options or {}
    output = Path(output_name)
    suffix = output.suffix
    tag = _DISC_TAG.search(output.stem)
    disc = tag.group(1).lower() if tag else ""

    group = safe_folder_name(options.get("game_group", ""))
    if not group:
        group = safe_folder_name(strip_disc_tag(output.name)) or safe_folder_name(output.stem)
    folder = f"{group}{suffix}"

    content = str(options.get("content_type", "")).lower()
    if content in ("update", "dlc"):
        return folder, output_name
    if _is_first_disc(disc):
        return folder, folder
    return folder, output_name


def disc_part(name: str) -> str:
    """`Disc 2` or `Side A` from a file name, or an empty string."""
    tag = _DISC_TAG.search(Path(name).stem)
    if not tag:
        return ""
    token = tag.group(1)
    if token.isdigit():
        return f"Disc {token}"
    return f"Side {token.upper()}"


def is_game_folder(folder: Path) -> bool:
    """True for a folder named like a ROM, such as `Game.chd`."""
    return folder.suffix.lower() in _game_folder_suffixes()


def system_folder_of(path: Path) -> Path:
    """The input's folder, or the one above it if the file is already in a game folder."""
    parent = path.parent
    return parent.parent if is_game_folder(parent) else parent


@lru_cache(maxsize=1)
def _game_folder_suffixes() -> frozenset[str]:
    return frozenset(known_extensions()) | _GAME_FOLDER_EXTRAS


def safe_folder_name(name: str) -> str:
    """Turn `text` into one safe folder name, or "" if that isn't possible.

    The text can come from an imported list, so `../../Startup` or `C:/Windows` must not get
    through. Separators are replaced instead of removed, because removing `../` from
    `....//` leaves `../`.
    """
    cleaned = "".join("_" if ch in _FORBIDDEN_IN_NAME else ch for ch in name).strip()
    # Cut first. Windows can't open names that end in a space or a dot.
    cleaned = cleaned[:_MAX_NAME].rstrip(". ")
    if not cleaned or cleaned in {".", ".."} or set(cleaned) <= {"."}:
        return ""
    if cleaned.upper().split(".")[0] in _RESERVED_ON_WINDOWS:
        return f"_{cleaned}"
    return cleaned


_ROMS_ROOT: dict[str, Path] = {}


def _roms_root(configured: str) -> Path:
    """Cached because this reads the disk and is called once per row."""
    cached = _ROMS_ROOT.get(configured)
    if cached is None:
        cached = esde.resolve_roms_root(Path(configured))
        _ROMS_ROOT[configured] = cached
    return cached


def forget_roms_root() -> None:
    """Clear the cache. The user may have copied a ROMs folder onto the card."""
    _ROMS_ROOT.clear()


def platform_destination(
    settings: FormatSettings, platform: str, path: Path | None = None,
) -> Path | None:
    return _destination(settings, platform, path or Path("."))


def device_staging(settings: FormatSettings) -> Path | None:
    """Local folder that stands in for the device's ROMs folder, or None."""
    if settings.device is None:
        return None
    base = Path(settings.staging_dir) if settings.staging_dir else None
    return staging_root(settings.device, base)


def _platform_dir(platform: str, root: Path | None, source: Path) -> str:
    """The folder name this card already uses for the platform, so a card with `genesis`
    doesn't get a second folder called `megadrive`.
    """
    folders = ESDE_PLATFORM_FOLDERS.get(platform, (platform,))
    own = ""
    for part in reversed(source.parts[:-1]):
        if part.casefold() in {"roms", "rom"}:
            break
        if FOLDER_TO_PLATFORM.get(part.casefold()) == platform:
            own = part
            break
    if root is not None:
        try:
            readable = root.is_dir()
        except OSError:
            readable = False
        if readable:
            if own and (root / own).is_dir():
                return own
            for name in folders:
                if (root / name).is_dir():
                    return name
    return own or folders[0]


def _destination(settings: FormatSettings, platform: str, path: Path) -> Path | None:
    """Folder for the result, or None to put it next to the input."""
    staging = device_staging(settings)
    if staging is not None and platform:
        return staging / _platform_dir(platform, staging, path)
    folder = usable_pc_folder(settings.esde_root)
    if folder and platform and staging is None:
        root = _roms_root(folder)
        return root / _platform_dir(platform, root, path)
    if settings.output_dir:
        return Path(settings.output_dir)
    return None
