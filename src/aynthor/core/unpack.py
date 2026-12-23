"""Look inside zip, 7z and RAR files and unpack them.

zip files are read by Python. 7z needs 7za, and RAR needs the full 7z.exe.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import tempfile
import zipfile
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from aynthor.core.converters.base import missing_tool, parse_progress
from aynthor.core.formats import known_extensions
from aynthor.core.sheets import SHEET_EXTS
from aynthor.core.system import run_tool, tool_path
from aynthor.core.text import human_size, leads_outside

ARCHIVE_EXTENSIONS = frozenset({".zip", ".7z", ".rar"})

# In these folders the zip is the game.
_ARCADE_PLATFORMS = frozenset({"fbneo", "mame", "arcade"})

# Tracks. Only the cue or GDI gets a row.
_NEEDS_SHEET = frozenset({".bin", ".img"})

# Skipped if there is a sheet with the same name, or the game would be converted twice.
_REDUNDANT_WITH_SHEET = frozenset({".iso"})
_TRACK_EXTS = _NEEDS_SHEET | {".raw", ".wav"}

# Space to leave free after unpacking.
_HEADROOM = 256 * 1024 * 1024

# So `Ys X_ Nordics` still matches `Ys X Nordics`.
_NAME_KEY = re.compile(r"[^a-z0-9]+")


class UnpackError(Exception):
    """The archive can't be opened or isn't safe to unpack."""


@dataclass(frozen=True)
class Member:
    name: str   # POSIX path inside the archive
    size: int   # unpacked, as the archive declares it


def is_archive(path: Path) -> bool:
    return path.suffix.lower() in ARCHIVE_EXTENSIONS


def should_peek(path: Path, platform: str = "") -> bool:
    """Whether to list this archive when it's added.

    A zip outside the arcade folders and any RAR, yes. A 7z only in a folder like psx,
    because for cartridges the 7z is the finished file.
    """
    if not is_archive(path):
        return False
    ext = path.suffix.lower()
    if ext == ".rar":
        return True
    from aynthor.core.esde import platform_from_path
    from aynthor.core.models import CompressionFormat
    from aynthor.core.presets import PRESETS

    platform = platform or platform_from_path(path)
    if platform in _ARCADE_PLATFORMS:
        return False
    if ext == ".zip":
        return True
    if ext == ".7z":
        if not platform:
            return False
        preset = PRESETS.get(platform)
        return preset is not None and preset.format != CompressionFormat.SEVEN_ZIP
    return False


def list_members(archive: Path) -> list[Member] | None:
    """Files in the archive, or None if it can't be read."""
    ext = archive.suffix.lower()
    try:
        if ext == ".zip":
            return _list_zip(archive)
        if ext == ".7z":
            return _list_7z(archive)
        if ext == ".rar":
            return _list_7z(archive, tool=_rar_tool())
    except (OSError, zipfile.BadZipFile, UnpackError):
        return None
    return None


def rom_members(members: list[Member]) -> list[str]:
    """The files that get a row.

    With a cue or GDI in the archive, its tracks and an ISO of the same disc are left out.
    Archives inside archives are ignored.
    """
    exts = (known_extensions() - ARCHIVE_EXTENSIONS) - _NEEDS_SHEET
    files = [
        PurePosixPath(m.name.replace("\\", "/"))
        for m in members
        if not m.name.endswith("/")
    ]
    sheets = {
        (path.parent, path.stem.lower())
        for path in files
        if path.suffix.lower() in SHEET_EXTS
    }
    chosen: list[str] = []
    for path in files:
        ext = path.suffix.lower()
        if ext not in exts:
            continue
        if ext in _REDUNDANT_WITH_SHEET and (path.parent, path.stem.lower()) in sheets:
            continue
        chosen.append(path.as_posix())
    return sorted(chosen)


def member_size(members: list[Member], name: str) -> int:
    """Unpacked size of a ROM in an archive, with its tracks if it's a cue sheet.

    The sheet can't be read before it's unpacked, so tracks are found by their folder and name.
    """
    wanted = PurePosixPath(name)
    size = sum(member.size for member in members if member.name.replace("\\", "/") == name)
    if wanted.suffix.lower() not in SHEET_EXTS:
        return size
    near = [(PurePosixPath(member.name.replace("\\", "/")), member.size) for member in members]
    near = [(path, length) for path, length in near if path.parent == wanted.parent]
    only_sheet = sum(path.suffix.lower() in SHEET_EXTS for path, _length in near) == 1
    return size + sum(
        length for path, length in near
        if path.suffix.lower() in _TRACK_EXTS
        and (only_sheet or path.stem.casefold().startswith(wanted.stem.casefold())))


def rom_files(files: Iterable[Path]) -> list[Path]:
    """The same for files found on disk.

    In a folder with a cue sheet the .bin files are tracks. In any other folder they are
    kept, because Mega Drive cartridges use .bin too.
    """
    paths = list(files)
    sheet_dirs = {p.parent for p in paths if p.suffix.lower() in SHEET_EXTS}
    sheet_stems = {
        (p.parent, p.stem.lower()) for p in paths if p.suffix.lower() in SHEET_EXTS
    }
    chosen: list[Path] = []
    for path in paths:
        ext = path.suffix.lower()
        if ext in _NEEDS_SHEET and path.parent in sheet_dirs:
            continue
        if ext in _REDUNDANT_WITH_SHEET and (path.parent, path.stem.lower()) in sheet_stems:
            continue
        chosen.append(path)
    return chosen


class ArchiveScratch:
    """One unpacked archive, shared by all jobs that need it."""

    def __init__(
        self,
        archive: Path,
        on_progress: Callable[[int], None] | None = None,
    ) -> None:
        self.archive = archive
        self.root = _scratch_dir(archive)
        self._listed: list[Member] = []
        try:
            self._listed = extract_all(archive, self.root, on_progress)
        except BaseException:
            _remove_tree(self.root)
            raise

    def path_for(self, member: str) -> Path:
        """The unpacked file for `member`.

        Names can come out differently after unpacking, so this also compares the plain
        name, a simplified name and the size.
        """
        found = _resolve_extracted(self.root, member, self._listed)
        if found is not None:
            return found
        sample = ", ".join(
            sorted(
                p.relative_to(self.root).as_posix()
                for p in self.root.rglob("*") if p.is_file()
            )[:5]
        ) or "nothing"
        raise UnpackError(
            f"{member} was not in {self.archive.name} after unpacking "
            f"(found: {sample})."
        )

    def close(self) -> None:
        _remove_tree(self.root)


def _remove_tree(path: Path) -> None:
    """Delete a folder, including read-only files."""

    def _writable(_func, name, _exc) -> None:
        with suppress(OSError):
            os.chmod(name, stat.S_IWRITE)
            _func(name)

    shutil.rmtree(path, onerror=_writable)


@contextmanager
def unpacked(
    archive: Path,
    member: str,
    on_progress: Callable[[int], None] | None = None,
) -> Iterator[Path]:
    """Unpack the archive, yield the file, and clean up afterwards.

    Everything is unpacked, because a cue sheet needs its tracks. The folder is next to the
    archive, since the system drive may be too small.
    """
    scratch = ArchiveScratch(archive, on_progress)
    try:
        yield scratch.path_for(member)
    finally:
        scratch.close()


def extract_all(
    archive: Path,
    into: Path,
    on_progress: Callable[[int], None] | None = None,
) -> list[Member]:
    """Unpack all files into `into` and return the list of them."""
    members = list_members(archive)
    if members is None:
        raise UnpackError(f"Cannot read {archive.name}.")
    for member in members:
        _check_member_name(member.name)
    declared = sum(m.size for m in members)
    free = shutil.disk_usage(into).free
    if declared + _HEADROOM > free:
        raise UnpackError(
            f"{archive.name} unpacks to {human_size(declared)} and only "
            f"{human_size(free)} is free next to it.")

    if archive.suffix.lower() == ".zip":
        _extract_zip(archive, into, declared, on_progress)
    elif archive.suffix.lower() == ".rar":
        _extract_7z(archive, into, on_progress, tool=_rar_tool())
    else:
        _extract_7z(archive, into, on_progress)

    written = [p for p in into.rglob("*") if p.is_file()]
    if not written:
        raise UnpackError(f"{archive.name} unpacked to an empty folder.")
    for extracted in written:
        if not extracted.resolve().is_relative_to(into.resolve()):
            raise UnpackError(f"{archive.name} wrote outside its scratch folder.")
    return members


def extract_member_to(
    archive: Path,
    member: str,
    destination: Path,
    on_progress: Callable[[int], None] | None = None,
) -> None:
    """Unpack one file straight to `destination`."""
    _check_member_name(member)
    listed = list_members(archive)
    if listed is None:
        raise UnpackError(f"Cannot read {archive.name}.")
    wanted = member.replace("\\", "/")
    size = _declared_size(listed, wanted)
    destination.parent.mkdir(parents=True, exist_ok=True)
    _require_space(destination.parent, size, Path(member).name)

    # On the same drive, so the last step is only a rename.
    staging = Path(tempfile.mkdtemp(prefix=".aynthor-member-", dir=destination.parent))
    try:
        if archive.suffix.lower() == ".zip":
            _extract_zip_member(archive, wanted, staging, size, on_progress)
        elif archive.suffix.lower() == ".rar":
            _extract_7z_member(
                archive, wanted, staging, on_progress,
                tool=_rar_tool(), listed=listed)
        else:
            _extract_7z_member(
                archive, wanted, staging, on_progress, listed=listed)
        found = _resolve_extracted(staging, wanted, listed)
        if found is None or not found.is_file():
            raise UnpackError(
                f"{member} was not in {archive.name} after unpacking.")
        if destination.exists():
            destination.unlink()
        os.replace(found, destination)
        # Set the time to now. An old date from the archive would make the batch think it
        # didn't write this file.
        with suppress(OSError):
            os.utime(destination, None)
        if on_progress:
            on_progress(100)
    finally:
        _remove_tree(staging)


_TITLE_ID_IN_NAME = re.compile(r"\[([0-9A-Fa-f]{16})\]")


def _require_space(folder: Path, needed: int, what: str) -> None:
    """Raise UnpackError if there isn't enough space."""
    if needed <= 0:
        return
    free = shutil.disk_usage(folder).free
    if needed + _HEADROOM > free:
        raise UnpackError(
            f"{what} needs {human_size(needed)} and only "
            f"{human_size(free)} is free next to it.")


def _safe_7z_mask(member: str) -> str | None:
    """Some 7-Zip versions read `[0100BAC01E57E800]` as a wildcard, so search for the title id
    instead.
    """
    name = Path(member.replace("\\", "/")).name
    match = _TITLE_ID_IN_NAME.search(name)
    if match:
        return f"*{match.group(1)}*"
    if "[" not in name and "]" not in name:
        return name
    return None


def _member_masks(member: str) -> list[str]:
    """What to ask 7-Zip for. The full path is first, as only that is always unique."""
    normalised = member.replace("\\", "/")
    masks = [normalised]
    fallback = _safe_7z_mask(normalised)
    if fallback and fallback != normalised:
        masks.append(fallback)
    return masks


def _extract_7z_member(
    archive: Path,
    member: str,
    into: Path,
    on_progress: Callable[[int], None] | None,
    tool: Path | None = None,
    listed: list[Member] | None = None,
) -> None:
    """Unpack one file with 7-Zip, or everything if that doesn't work."""
    for mask in _member_masks(member):
        _extract_7z(
            archive, into, on_progress, tool=tool, member=mask, recursive=True)
        if any(path.is_file() for path in into.rglob("*")):
            return
    # Until now only the one file was checked.
    _require_space(into, sum(m.size for m in listed or []), archive.name)
    _extract_7z(archive, into, on_progress, tool=tool)


def _extract_zip_member(
    archive: Path,
    member: str,
    into: Path,
    size: int,
    on_progress: Callable[[int], None] | None,
) -> None:
    with zipfile.ZipFile(archive) as opened:
        entries = opened.infolist()
        info = next(
            (e for e in entries if e.filename.replace("\\", "/") == member), None)
        if info is None:
            # Two discs can have the same file name, so it has to be the only match.
            wanted = Path(member).name
            by_name = [
                e for e in entries
                if Path(e.filename.replace("\\", "/")).name == wanted
            ]
            if len(by_name) == 1:
                info = by_name[0]
            elif by_name:
                raise UnpackError(
                    f"{archive.name} holds {len(by_name)} files called "
                    f"{wanted}; cannot tell which one {member} is.")
        if info is None:
            raise UnpackError(f"{member} is not in {archive.name}.")
        try:
            opened.extract(info, into)
        except NotImplementedError:
            _extract_7z(archive, into, on_progress, member=member)
    if on_progress:
        on_progress(100 if size else 99)


def _declared_size(listed: list[Member], name: str) -> int:
    """Unpacked size of a file, or 0. Two discs can share a file name, so the path counts."""
    exact = [m.size for m in listed if m.name.replace("\\", "/") == name]
    by_name = [m.size for m in listed if Path(m.name).name == Path(name).name]
    return exact[0] if exact else by_name[0] if len(by_name) == 1 else 0


def _name_key(name: str) -> str:
    return _NAME_KEY.sub("", Path(name).stem.casefold())


def _resolve_extracted(root: Path, member: str, listed: list[Member]) -> Path | None:
    """The unpacked file for `member`. 7-Zip sometimes writes another name than it lists, so
    look for one file with the same name, then a similar name, then the same size.
    """
    wanted = PurePosixPath(member.replace("\\", "/"))
    exact = root / wanted
    if exact.is_file():
        return exact

    files = [path for path in root.rglob("*") if path.is_file()]
    same_type = [path for path in files if path.suffix.casefold() == wanted.suffix.casefold()]
    size = _declared_size(listed, wanted.as_posix())
    for matches in (
        [path for path in files if path.name == wanted.name],
        [path for path in files if path.as_posix().endswith(f"/{wanted}")],
        [path for path in same_type if _name_key(path.name) == _name_key(wanted.name)],
        [path for path in same_type if size and path.stat().st_size == size],
    ):
        if len(matches) == 1:
            return matches[0]
    return None


def _list_zip(archive: Path) -> list[Member]:
    with zipfile.ZipFile(archive) as opened:
        return [Member(info.filename, info.file_size)
                for info in opened.infolist() if not info.is_dir()]


def _extract_zip(archive: Path, into: Path, total: int,
                 on_progress: Callable[[int], None] | None) -> None:
    done = 0
    last = -1
    try:
        with zipfile.ZipFile(archive) as opened:
            for info in opened.infolist():
                if info.is_dir():
                    continue
                opened.extract(info, into)
                done += info.file_size
                if on_progress and total:
                    pct = min(99, int(done * 100 / total))
                    if pct != last:
                        last = pct
                        on_progress(pct)
    except NotImplementedError:
        # Deflate64. Windows uses it for zips over 2 GB.
        _extract_7z(archive, into, on_progress)


def _list_7z(archive: Path, tool: Path | None = None) -> list[Member]:
    seven = tool if tool is not None else tool_path("7za")
    if not seven.is_file():
        raise UnpackError(missing_tool("7-Zip (7za)", seven.parent))
    result = run_tool(seven, ["l", "-slt", "-ba", "-sccUTF-8", str(archive)])
    if result.returncode > 1:
        raise UnpackError((result.stderr or result.stdout or "7za failed").strip())
    return _parse_7z_listing(result.stdout)


def _parse_7z_listing(text: str) -> list[Member]:
    """Read the output of `7z l -slt`. Folders have a `D` in their attributes."""
    members: list[Member] = []
    block: dict[str, str] = {}

    def flush() -> None:
        name = block.get("Path")
        # Can be `A`, `RA`, `D`, or `D_ drwxr-xr-x` for archives from other systems.
        attributes = block.get("Attributes", "").split(" ")[0]
        if name and "D" not in attributes:
            try:
                size = int(block.get("Size", "0") or 0)
            except ValueError:
                size = 0
            members.append(Member(name.replace("\\", "/"), size))
        block.clear()

    for line in text.splitlines():
        if not line.strip():
            flush()
            continue
        key, sep, value = line.partition(" = ")
        if sep:
            block[key.strip()] = value.strip()
    flush()
    return members


def _extract_7z(
    archive: Path,
    into: Path,
    on_progress: Callable[[int], None] | None,
    tool: Path | None = None,
    member: str | None = None,
    *,
    recursive: bool = False,
) -> None:
    seven = tool if tool is not None else tool_path("7za")
    if not seven.is_file():
        raise UnpackError(missing_tool("7-Zip (7za)", seven.parent))

    def emit(line: str) -> None:
        if on_progress is not None and (pct := parse_progress(line)) is not None:
            on_progress(min(99, pct))

    args = ["x", str(archive), f"-o{into}", "-y", "-bsp1", "-sccUTF-8"]
    if recursive:
        args.append("-r")
    if member:
        # `-i!`, because a name that starts with a dash would be read as an option.
        args.append(f"-i!{member}")
    # 1 is only a warning.
    result = run_tool(seven, args, on_output=emit)
    if result.returncode > 1:
        raise UnpackError((result.stderr or result.stdout or "7za failed").strip())


def _rar_tool() -> Path:
    """The full 7z.exe, from `tools/` or an installed 7-Zip."""
    bundled = tool_path("7z")
    if bundled.is_file():
        return bundled
    for folder in (
        os.environ.get("PROGRAMFILES", r"C:\Program Files"),
        os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
    ):
        candidate = Path(folder) / "7-Zip" / "7z.exe"
        if candidate.is_file():
            return candidate
    raise UnpackError(
        "RAR needs full 7-Zip (7z.exe). 7za cannot open RAR. "
        "Install 7-Zip from 7-zip.org, or copy 7z.exe and 7z.dll into tools/."
    )


def _check_member_name(name: str) -> None:
    if leads_outside(name):
        raise UnpackError(f"This archive isn't safe to unpack. It has a file called {name}.")


def _scratch_dir(archive: Path) -> Path:
    for parent in (archive.parent, None):
        try:
            return Path(tempfile.mkdtemp(prefix=".aynthor-unpack-", dir=parent))
        except OSError:
            continue
    raise UnpackError("No writable folder to unpack into.")
