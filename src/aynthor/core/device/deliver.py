"""Send a finished game to the device.

Games are converted into a staging folder with the same layout as the device, such as
`Staging/AYN Thor/disk/psx/Game.chd`. If sending fails, the file stays there and the next
Start sends it without converting it again.
"""

from __future__ import annotations

import itertools
import json
import re
import shutil
from collections.abc import Iterable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from aynthor.core.device.fs import (
    Cancelled,
    DeviceError,
    DeviceFS,
    DeviceTarget,
    Progress,
    SendCancelled,
)
from aynthor.core.sheets import SHEET_EXTS, relative_tracks, tracks
from aynthor.core.system import app_data_dir
from aynthor.core.text import human_size

# Space to leave free on the device.
HEADROOM = 64 * 1024 * 1024

_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def staging_root(target: DeviceTarget, base: Path | None = None) -> Path:
    """Local folder that stands in for the device's ROMs folder."""
    root = base if base is not None else app_data_dir() / "Staging"
    device = _UNSAFE.sub("_", target.device_name).strip(". ") or "Device"
    storage = _UNSAFE.sub("_", target.storage).strip(". ") or "Storage"
    return root / device / storage


def remote_for(local: Path, staging: Path) -> PurePosixPath | None:
    """Path on the device for a staged file, or None for any other file."""
    try:
        relative = local.relative_to(staging)
    except ValueError:
        return None
    if not relative.parts:
        return None
    return PurePosixPath(*relative.parts)


@dataclass(frozen=True)
class Plan:
    remote: PurePosixPath | None   # None: leave this job out
    replace: bool = False          # an older copy is removed first
    reason: str = ""


def _taken(sent: Iterable[PurePosixPath], path: PurePosixPath) -> bool:
    # The device doesn't tell `Game.chd` and `game.chd` apart.
    wanted = str(path).casefold()
    return any(str(other).casefold() == wanted for other in sent)


def plan(fs: DeviceFS, remote: PurePosixPath, policy: str, sent: Iterable[PurePosixPath],
         *, folder: bool = False) -> Plan:
    """Decide whether to send, replace or rename.

    `sent` is what this run has already sent. With `folder` the result is a folder, and one
    that is there already gets the files it's missing.
    """
    taken = _taken(sent, remote)
    existing = fs.stat(remote)
    if existing is not None and existing.is_dir:
        if folder:
            return Plan(remote, replace=policy == "overwrite")
        raise DeviceError(
            f"There is a folder called {remote.name} on {fs.label} where the file should go.")
    if existing is None and not taken:
        return Plan(remote)
    if policy == "skip":
        return Plan(None, reason=f"Already on {fs.label}")
    if policy == "overwrite" and not taken:
        return Plan(remote, replace=True)
    # A file from this run is another game, so it is never replaced.
    for number in itertools.count(1):
        free = remote.with_name(f"{remote.stem}_{number}{remote.suffix}")
        if not _taken(sent, free) and fs.stat(free) is None:
            return Plan(free)
    raise AssertionError("unreachable")


@dataclass
class _Part:
    local: Path
    remote: PurePosixPath
    size: int


def _parts(local: Path, remote: PurePosixPath) -> list[_Part]:
    """Every file to send, in order.

    A cue or GDI goes after its tracks. The next run looks for it, so a disc that was cut
    off is sent again.
    """
    if local.is_dir():
        found = [(path, remote.joinpath(*path.relative_to(local).parts))
                 for path in sorted(local.rglob("*")) if path.is_file()]
    else:
        found = [(local.parent.joinpath(*track.parts), remote.parent / track)
                 for track in relative_tracks(local)]
        found.append((local, remote))
    return [_Part(path, there, path.stat().st_size) for path, there in found]


def _is_ours(fs: DeviceFS, part: _Part, remote: PurePosixPath) -> bool:
    """True if a file on the device is left over from an earlier try at the same game.

    Discs can share a folder and both have a `track01.bin`, so the name alone isn't enough.
    """
    if remote in part.remote.parents or part.remote.stem.casefold().startswith(
            remote.stem.casefold()):
        return True
    return not any(PurePosixPath(entry.name).suffix.lower() in SHEET_EXTS
                   for entry in fs.listdir(remote.parent))


def send(fs: DeviceFS, local: Path, decided: Plan,
         on_progress: Progress | None = None,
         cancelled: Cancelled | None = None,
         sent: Iterable[PurePosixPath] = ()) -> list[PurePosixPath]:
    """Copy a file, a folder, or a disc with its tracks to the device.

    Everything that could go wrong is checked before the first file is touched. Returns the
    files that are on the device now.
    """
    if decided.remote is None:
        raise ValueError("this job was left out")
    if cancelled is not None and cancelled():
        raise SendCancelled("Stopped before the file was sent.")
    parts = _parts(local, decided.remote)
    if not parts:
        raise DeviceError(f"{local.name} is empty.")

    freed = 0
    waiting: list[_Part] = []
    for part in parts:
        if _taken(sent, part.remote):
            raise DeviceError(
                f"{part.remote.name} is already used by another game in this run. "
                "Put each game in its own folder.")
        existing = fs.stat(part.remote)
        if existing is None or decided.replace:
            waiting.append(part)
        if existing is None:
            continue
        if existing.is_dir:
            raise DeviceError(f"There is a folder called {part.remote.name} on {fs.label} "
                              "where the file should go.")
        if decided.replace:
            freed += existing.size
        elif existing.size != part.size or not _is_ours(fs, part, decided.remote):
            raise DeviceError(f"{part.remote.name} is already on {fs.label}. "
                              "Put each game in its own folder.")

    total = sum(part.size for part in waiting)
    free = fs.free_space()
    if total + HEADROOM > free + freed:
        raise DeviceError(f"{local.name} needs {human_size(total)} and {fs.label} has "
                          f"{human_size(free)} left.")

    done = 0
    for part in waiting:
        if cancelled is not None and cancelled():
            raise SendCancelled("Stopped before the file was sent.")

        def progress(percent: int, before: int = done, size: int = part.size) -> None:
            if on_progress is not None and total:
                on_progress(min(100, (before + size * percent // 100) * 100 // total))

        _copy(fs, part, replace=decided.replace, on_progress=progress, cancelled=cancelled)
        done += part.size
    return [part.remote for part in parts]


def _copy(fs: DeviceFS, part: _Part, *, replace: bool, on_progress: Progress,
          cancelled: Cancelled | None) -> None:
    fs.mkdirs(part.remote.parent)
    if replace and fs.stat(part.remote) is not None:
        fs.remove(part.remote)
    fs.upload(part.local, part.remote, on_progress, cancelled)
    landed = fs.stat(part.remote)
    if landed is None or landed.size != part.size:
        raise DeviceError(
            f"{part.remote.name} arrived on {fs.label} at the wrong size. "
            "Unplug the cable, plug it back in and press Start again.")


def _marker(staged: Path) -> Path:
    return staged.with_name(staged.name + ".aynthor.json")


def fingerprint(source: Path, member: str, fmt: str, options: dict) -> dict:
    """Everything the staged file depends on. If any of it changes, it's converted again."""
    stat = source.stat()
    wanted = {k: v for k, v in options.items()
              if k not in ("on_conflict", "delete_source", "keys_path")}
    return {
        "source": str(source),
        "member": member,
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "format": fmt,
        "options": json.loads(json.dumps(wanted, default=str, sort_keys=True)),
    }


def can_reuse(staged: Path, made_from: dict) -> bool:
    try:
        stored = json.loads(_marker(staged).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not staged.is_file() or staged.stat().st_size != stored.get("output_size"):
        return False
    stored.pop("output_size", None)
    return stored == made_from


def remember(staged: Path, made_from: dict) -> None:
    record = dict(made_from, output_size=staged.stat().st_size)
    _marker(staged).write_text(json.dumps(record, sort_keys=True), encoding="utf-8")


def clear(staged: Path) -> None:
    """Delete a staged game and its record, then the folders that leaves empty."""
    if staged.is_dir():
        shutil.rmtree(staged, ignore_errors=True)
    for path in (*tracks(staged), _marker(staged), staged):
        with suppress(OSError):
            path.unlink(missing_ok=True)
    folder = staged.parent
    for _ in range(3):
        try:
            folder.rmdir()
        except OSError:
            break
        folder = folder.parent
