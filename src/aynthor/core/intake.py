"""Turn a dropped file into queue rows.

An archive gets a row for each ROM inside it, so the platform and format come from the ROM
and not from the zip.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from aynthor.core.formats import format_info, natural_mode, suggest_output_path
from aynthor.core.models import CompressionFormat, ConversionMode, QueueItem
from aynthor.core.output import (
    member_name,
    output_for,
    safe_folder_name,
    strip_disc_tag,
)
from aynthor.core.presets import PresetTable, detect_platform_format
from aynthor.core.settings import FormatSettings
from aynthor.core.sheets import disc_size
from aynthor.core.switch import (
    detect_content_type,
    is_switch_rom,
    normalize_game_name,
    title_family,
)
from aynthor.core.unpack import is_archive, list_members, member_size, rom_members, should_peek


def folder_label(added: Path, file: Path) -> str:
    """Path to show for a file from an added folder, such as `psx/Game.chd`."""
    try:
        return file.relative_to(added.parent).as_posix()
    except ValueError:
        return file.name


def queue_items_for(
    path: Path,
    settings: FormatSettings,
    *,
    label: str = "",
    presets: PresetTable | None = None,
) -> tuple[list[QueueItem], str | None]:
    """Return (rows, reason it was skipped)."""
    if should_peek(path):
        listed = list_members(path)
        if listed is not None:
            roms = rom_members(listed)
            items: list[QueueItem] = []
            last_reason: str | None = None
            for member in roms:
                item, reason = _one(
                    path, settings, label, member, presets,
                    source_bytes=member_size(listed, member))
                if item is not None:
                    items.append(item)
                else:
                    last_reason = reason
            if items:
                return _grouped_archive_items(path, items, settings), None
            if roms:
                return [], last_reason or f"{path.name}: no convertible ROM inside"
        if listed is None and path.suffix.lower() == ".rar":
            # The RAR couldn't be read at all.
            return [], (
                f"{path.name}: cannot read this RAR. 7za cannot open RAR; "
                "install 7-Zip (7z.exe) from 7-zip.org."
            )
    return _as_list(_one(path, settings, label, "", presets))


def _grouped_archive_items(
    archive: Path, items: list[QueueItem], settings: FormatSettings,
) -> list[QueueItem]:
    """Group the discs from one zip into a game named after the zip.

    A zip with several different games isn't grouped. They would all get the same file name.
    """
    if len(items) <= 1:
        return items
    if len({_title_key(item) for item in items if not item.game_group}) > 1:
        return items
    group = safe_folder_name(strip_disc_tag(archive.name)) or safe_folder_name(archive.stem)
    if not group:
        return items
    grouped: list[QueueItem] = []
    for item in items:
        if item.game_group:
            grouped.append(item)
            continue
        options = dict(item.tool_options or {})
        options["game_group"] = group
        item.tool_options = options
        item.game_group = group
        if item.format is not None:
            item.output = output_for(
                item.path, item.format, item.mode, settings, options,
                item.platform, item.member)
        grouped.append(item)
    return grouped


def _title_key(item: QueueItem) -> str:
    """A title that is the same for every disc of a game."""
    name = member_name(item.member) if item.member else item.path.name
    return (strip_disc_tag(name) or Path(name).stem).casefold()


def _as_list(
    result: tuple[QueueItem | None, str | None],
) -> tuple[list[QueueItem], str | None]:
    item, reason = result
    if item is None:
        return [], reason
    return [item], None


def _one(
    path: Path,
    settings: FormatSettings,
    label: str,
    member: str,
    presets: PresetTable | None,
    *,
    source_bytes: int = 0,
) -> tuple[QueueItem | None, str | None]:
    source = path.parent.joinpath(*PurePosixPath(member).parts) if member else path
    detected = detect_platform_format(source, presets)
    shown = source.name if member else path.name
    if detected.skip:
        return None, f"{shown}: {detected.skip_reason}"
    fmt = detected.format
    if fmt is None:
        return None, f"{shown}: no format handles this file"

    options = with_switch_metadata(source, fmt, dict(detected.tool_options))
    platform = detected.platform or ""
    mode = row_mode(source, fmt, options, settings, member)
    output = output_for(path, fmt, mode, settings, options, platform, member)
    # Without a ROM to convert this zip is left alone, and packing it into a 7z would hide
    # its content. If the zip couldn't be read, it is still packed.
    if (not member and is_archive(path) and fmt is CompressionFormat.SEVEN_ZIP
            and output.suffix.lower() != path.suffix.lower()
            and list_members(path) is not None):
        return None, f"{shown}: left as it is. Nothing inside is a ROM this app converts."

    if (not member and is_archive(path) and fmt is not CompressionFormat.SEVEN_ZIP):
        # chdman and the others can't read a zip.
        return None, f"{path.name}: no convertible ROM inside"

    size = source_bytes
    if size <= 0 and not member:
        size = disc_size(path)

    return QueueItem(
        path=path,
        format=fmt,
        mode=mode,
        output=output,
        tool_options=options,
        platform=platform,
        game_group=options.get("game_group", ""),
        content_type=options.get("content_type", ""),
        member=member,
        source_bytes=size,
        label=label,
    ), None


def row_mode(
    source: Path,
    fmt: CompressionFormat,
    options: dict,
    settings: FormatSettings,
    member: str = "",
) -> ConversionMode:
    """What to do with a row unless the user picks something else.

    A `.chd` is opened, but with a card or handheld chosen it is copied there. The queue
    asks again whenever the destination changes.
    """
    if _should_place(source, fmt, options, settings, member):
        return ConversionMode.MOVE
    return natural_mode(source, fmt)


def _should_place(
    source: Path,
    fmt: CompressionFormat,
    options: dict,
    settings: FormatSettings,
    member: str,
) -> bool:
    """True for a file that is ready for its platform and only needs copying."""
    if fmt in (CompressionFormat.NDS_TRIM, CompressionFormat.DEC_3DS):
        return False
    if source.suffix.lower() in format_info(fmt).reverse_on:
        return bool(settings.game_folders or member or settings.has_destination)
    suggested = suggest_output_path(source, fmt, ConversionMode.COMPRESS, options)
    if suggested.suffix.lower() != source.suffix.lower():
        return False
    return bool(settings.game_folders or member or settings.has_destination)


def with_switch_metadata(path: Path, fmt: CompressionFormat, options: dict) -> dict:
    if fmt != CompressionFormat.NSZ and not is_switch_rom(path):
        return options
    options.setdefault("game_group", normalize_game_name(path))
    options.setdefault("content_type", detect_content_type(path).value)
    if family := title_family(path):
        options.setdefault("title_family", family)
    return options
