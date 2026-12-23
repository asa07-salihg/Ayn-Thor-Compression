"""Game folders: which one a row belongs to, and which ones are on the card."""

from __future__ import annotations

import os
from pathlib import Path

from aynthor.core.esde import is_platform_folder, platform_from_path
from aynthor.core.formats import known_extensions
from aynthor.core.models import QueueItem
from aynthor.core.output import (
    aligned_folder,
    file_name_in_folder,
    is_game_folder,
    output_for,
    safe_folder_name,
    strip_disc_tag,
    system_folder_of,
)
from aynthor.core.settings import FormatSettings
from aynthor.core.switch import titles_share_game
from aynthor.core.unpack import rom_files

_SKIP_DIR_NAMES = frozenset({
    "__pycache__", ".git", "node_modules", "System Volume Information",
})


def discover_folders(root: Path) -> list[Path]:
    """Folders to show in the queue after Add folder, including empty ones.

    A ROMs folder isn't shown itself, only psx, snes and so on.
    """
    if not root.is_dir():
        return []
    found: list[Path] = []
    try:
        child_dirs = [p for p in root.iterdir() if p.is_dir() and _keep_dir(p)]
    except OSError:
        child_dirs = []
    if is_game_folder(root) or is_platform_folder(root) or not child_dirs:
        found.append(root)
    found.extend(_walk_dirs(root))
    return _unique_paths(found)


def find_roms(root: Path) -> list[Path]:
    """All ROMs below `root`, except those in skipped folders."""
    extensions = known_extensions()
    found: list[Path] = []
    for folder, names, files in os.walk(root):
        names[:] = [name for name in names if _keep_dir(Path(name))]
        # macOS leaves a hidden `._Game.iso` beside each file it copies to a card.
        found += [Path(folder, name) for name in files
                  if not name.startswith(".") and Path(name).suffix.lower() in extensions]
    return rom_files(sorted(found))


def _walk_dirs(root: Path) -> list[Path]:
    """All folders below `root`. Skipped folders are not entered."""
    found: list[Path] = []
    try:
        children = sorted(p for p in root.iterdir() if p.is_dir())
    except OSError:
        return found
    for child in children:
        if not _keep_dir(child):
            continue
        found.append(child)
        found.extend(_walk_dirs(child))
    return found


def folder_kind(path: Path) -> str:
    if is_game_folder(path):
        return "game"
    if is_platform_folder(path):
        return "platform"
    return "dir"


def best_disk_game_folder(title: str, folders: list[Path]) -> Path | None:
    """The shortest game folder name that `title` starts with, or the other way round.

    `Ys X Nordics` matches `Ys X Nordics DLC Pack`. Disc tags are ignored.
    """
    needle = (strip_disc_tag(title) or title).strip()
    if not needle:
        return None
    best: Path | None = None
    best_len = 10**9
    for folder in folders:
        if not is_game_folder(folder):
            continue
        stem = folder.stem
        if not titles_share_game(needle, stem):
            continue
        if len(stem) < best_len:
            best = folder
            best_len = len(stem)
    return best


def on_disk_members(folder: Path) -> list[Path]:
    """ROMs already in a game folder on the card."""
    if not folder.is_dir():
        return []
    roms = known_extensions()
    found: list[Path] = []
    try:
        children = list(folder.iterdir())
    except OSError:
        return []
    for path in children:
        if path.is_file() and path.suffix.lower() in roms:
            found.append(path)
    return sorted(found, key=lambda p: p.name.lower())


def rename_game_folder(folder: Path, new_stem: str) -> Path:
    """Rename the folder and the main file in it, because ES-DE needs both names to match."""
    stem = safe_folder_name(new_stem) or new_stem.strip()
    if not stem:
        raise ValueError("empty folder name")
    target = folder.with_name(f"{stem}{folder.suffix}")
    if target == folder:
        return folder
    if target.exists():
        raise FileExistsError(f"already exists: {target.name}")
    # Check everything before the first rename, so a failure changes nothing.
    primary_name = folder.name
    primary = folder / primary_name
    renames_primary = primary.is_file() and primary_name != target.name
    if renames_primary and (folder / target.name).exists():
        raise FileExistsError(f"already exists: {target.name}")

    folder.rename(target)
    if renames_primary:
        try:
            (target / primary_name).rename(target / target.name)
        except OSError:
            target.rename(folder)
            raise
    return target


def _keep_dir(path: Path) -> bool:
    name = path.name
    return not (name.startswith(".") or name in _SKIP_DIR_NAMES)


def _unique_paths(paths: list[Path]) -> list[Path]:
    seen: set[Path] = set()
    unique: list[Path] = []
    for path in paths:
        try:
            resolved = path.resolve()
        except OSError:
            resolved = path
        if resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return unique


def group_folder_name(item: QueueItem, settings: FormatSettings) -> str:
    """Game folder for this row, or an empty string."""
    options = item.tool_options or {}
    if forced := str(options.get("game_folder", "")):
        content = str(options.get("content_type", "")).lower()
        if options.get("disk_anchor") or content in ("update", "dlc"):
            return forced
        return aligned_folder(forced, item.output.name) if item.output.suffix else forced
    if is_game_folder(item.output.parent):
        return item.output.parent.name
    if is_game_folder(item.path.parent):
        if item.format is not None:
            content = str(options.get("content_type", "")).lower()
            if content in ("update", "dlc"):
                return item.path.parent.name
            return aligned_folder(item.path.parent.name, item.output.name)
        return item.path.parent.name
    if item.game_group and settings.game_folders:
        suffix = item.output.suffix or Path(item.source_name).suffix
        return f"{safe_folder_name(item.game_group)}{suffix}"
    return ""


def assign_to_folder(
    item: QueueItem,
    folder: str,
    settings: FormatSettings,
    *,
    platform: str = "",
) -> QueueItem:
    """Move the row to `folder`. The main file gets the folder's name."""
    options = dict(item.tool_options or {})
    platform = platform or item.platform
    options["game_group"] = safe_folder_name(Path(folder).stem)
    options["game_folder"] = folder
    item.tool_options = options
    item.game_group = options["game_group"]
    if platform:
        item.platform = platform
    if item.format is None:
        name = file_name_in_folder(folder, item.source_name, options)
        item.output = system_folder_of(item.path) / folder / name
        return item
    item.output = output_for(
        item.path, item.format, item.mode, settings, options, item.platform, item.member)
    return item


def unassign(item: QueueItem, settings: FormatSettings) -> QueueItem:
    options = dict(item.tool_options or {})
    options.pop("game_folder", None)
    item.tool_options = options
    if item.format is None:
        item.output = item.path
        return item
    item.output = output_for(
        item.path, item.format, item.mode, settings, options, item.platform, item.member)
    return item


def folder_platform(folder: Path) -> str:
    return platform_from_path(folder)
