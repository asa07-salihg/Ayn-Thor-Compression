"""The formats the app knows, and how their output files are named."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from aynthor.core.ctr.z3ds import CONTAINER_EXTENSIONS
from aynthor.core.models import CompressionFormat, ConversionMode


@dataclass(frozen=True)
class FormatInfo:
    format: CompressionFormat
    label: str
    platform: str
    extensions: tuple[str, ...]
    tool: str
    reason: str = ""  # why this format is the right target for that platform
    notes: str = ""   # shown above the format's options
    plain: str = ""   # one sentence for someone who has never heard of the format
    # Extensions of finished files in this format. Adding one of those means opening it. It
    # stays empty for 7z and ZIP, which emulators read as they are.
    reverse_on: tuple[str, ...] = ()
    reverse: str = ""   # what opening such a file is called, if it can be done


FORMAT_CATALOG: tuple[FormatInfo, ...] = (
    FormatInfo(
        CompressionFormat.CHD,
        "CHD",
        "PS1, PS2, PSP, Dreamcast",
        (".cue", ".bin", ".iso", ".gdi", ".chd", ".img"),
        "chdman",
        reverse_on=(".chd",),
        reverse="Decompress",
        reason="One file instead of cue and bin, and the common disc emulators read it.",
        notes="NetherSX2 can't read a CHD made with zstd. Use zlib and hunk 2048 for PS2.",
        plain="A compressed disc image. Most disc emulators open it directly.",
    ),
    FormatInfo(
        CompressionFormat.RVZ,
        "RVZ",
        "GameCube, Wii",
        (".iso", ".wbfs", ".rvz", ".wia", ".gcz"),
        "DolphinTool",
        reverse_on=(".rvz",),
        reverse="Decompress",
        reason="Dolphin's own format. It leaves out the padding on Nintendo discs, "
               "which GCZ and WBFS keep.",
        notes="The defaults are Dolphin's own: zstd level 5 and block size 131072.",
        plain="Dolphin's compressed format for GameCube and Wii discs.",
    ),
    FormatInfo(
        CompressionFormat.CSO,
        "CSO",
        "PSP (alternative to CHD)",
        (".iso", ".cso", ".zso", ".dax"),
        "maxcso",
        reverse_on=(".cso", ".zso", ".dax"),
        reverse="Decompress",
        reason="A bit smaller than CHD for PSP games, and PPSSPP reads it.",
        notes="ZSO is slightly larger but faster to read on weak hardware.",
        plain="A compressed PSP disc that PPSSPP opens directly.",
    ),
    FormatInfo(
        CompressionFormat.Z3DS,
        "ZCCI",
        "Nintendo 3DS",
        (".cci", ".cia", ".3ds", ".cxi", ".3dsx",
         ".zcci", ".zcia", ".zcxi", ".z3dsx", ".z3ds"),
        "rom-converto (or z3ds_compressor)",
        reverse_on=(".zcci", ".zcia", ".zcxi", ".z3dsx", ".z3ds"),
        reverse="Decompress",
        reason="The only compressed 3DS format Azahar opens. It saves about a quarter.",
        notes="The game has to be decrypted first, because encrypted data doesn't compress. "
              "Opening it later gives back exactly the same file.",
        plain="A compressed 3DS game that Azahar opens directly.",
    ),
    FormatInfo(
        CompressionFormat.NDS_TRIM,
        "NDS trim",
        "Nintendo DS",
        (".nds",),
        "ndstrim",
        reason="melonDS can't read archives, so this is the only way to make a DS game "
               "smaller.",
        notes="DS games are small anyway. Only a few have a lot of unused space.",
        plain="Cuts the unused space off the end of a DS game.",
    ),
    FormatInfo(
        CompressionFormat.NSZ,
        "NSZ",
        "Nintendo Switch",
        (".nsp", ".xci", ".nsz", ".xcz"),
        "nsz",
        reverse_on=(".nsz", ".xcz"),
        reverse="Decompress",
        reason="Smaller, and it still installs, because the signatures stay as they are.",
        notes="Needs your own prod.keys. The base game, update and DLC are separate files.",
        plain="A compressed Switch file that installs just like the original.",
    ),
    FormatInfo(
        CompressionFormat.SEVEN_ZIP,
        "7z / ZIP",
        "SNES, GBA, GB, GBC, Mega Drive, Master System, Game Gear, "
        "PC Engine, 32X, SG-1000, arcade",
        (".sfc", ".smc", ".gba", ".gb", ".gbc", ".md", ".gen", ".smd",
         ".sms", ".gg", ".pce", ".32x", ".sg", ".7z", ".zip"),
        "7-Zip",
        reverse="Unzip",
        reason="Cartridge ROMs compress well, and RetroArch opens a 7z directly.",
        notes="FBNeo and MAME need ZIP. They can't open a 7z.",
        plain="Packs the game into an archive that RetroArch opens directly.",
    ),
    FormatInfo(
        CompressionFormat.WUA,
        "WUA",
        "Wii U",
        (".wud", ".wux", ".wua"),
        "rom-converto",
        reason="One file for the game, its update and its DLC.",
        notes="A .wud or .wux image needs its disc key. A WUA can't be converted back.",
        plain="Packs a Wii U game, its update and its DLC into one file for Cemu.",
    ),
    # Last, because `detect_format` takes the first match and a .cia or .3ds should become
    # ZCCI.
    FormatInfo(
        CompressionFormat.DEC_3DS,
        "Decrypt 3DS",
        "Nintendo 3DS (.cia / .3ds / .cci)",
        (".cia", ".3ds", ".cci"),
        "ctrtool + decrypt + makerom",
        reason="Games dumped from a console are encrypted and can't be compressed like that.",
        notes="Works with .3ds, .cci and .cia files. DSiWare isn't supported.",
        plain="Removes the encryption from a 3DS game so it can be compressed.",
    ),
)

_BY_FORMAT = {info.format: info for info in FORMAT_CATALOG}


def format_info(fmt: CompressionFormat) -> FormatInfo:
    return _BY_FORMAT[fmt]


def detect_format(path: Path) -> FormatInfo | None:
    """The first format that takes this extension, or None."""
    ext = path.suffix.lower()
    for info in FORMAT_CATALOG:
        if ext in info.extensions:
            return info
    return None


def natural_mode(path: Path, target: CompressionFormat) -> ConversionMode:
    """COMPRESS, or DECOMPRESS for a file that is already in this format.

    A 7z or zip stays as it is, because emulators read those directly.
    """
    if path.suffix.lower() in format_info(target).reverse_on:
        return ConversionMode.DECOMPRESS
    return ConversionMode.COMPRESS


def can_reverse(path: Path, fmt: CompressionFormat) -> bool:
    """True if `path` is a finished file in this format that can be opened again."""
    info = format_info(fmt)
    finished = (".7z", ".zip") if fmt is CompressionFormat.SEVEN_ZIP else info.reverse_on
    return bool(info.reverse) and path.suffix.lower() in finished


def known_extensions() -> set[str]:
    return {ext for info in FORMAT_CATALOG for ext in info.extensions} | {".rar"}


def file_dialog_filter() -> str:
    """The filter for the Add files window.

    Windows cuts a long list of extensions off at the end, so archives come first and have a
    group of their own.
    """
    claimed: set[str] = set()
    parts: list[str] = []

    def add(label: str, extensions: tuple[str, ...] | list[str]) -> None:
        unique = [ext for ext in extensions if ext not in claimed]
        if not unique:
            return
        claimed.update(unique)
        patterns = " ".join(f"*{ext}" for ext in unique)
        parts.append(f"{label} ({patterns})")

    add("Archives", (".zip", ".7z", ".rar"))
    for info in FORMAT_CATALOG:
        add(info.label, info.extensions)
    parts.append("All files (*)")
    return ";;".join(parts)


_COMPRESS_SUFFIX = {
    CompressionFormat.CHD: ".chd",
    CompressionFormat.RVZ: ".rvz",
    CompressionFormat.CSO: ".cso",
    CompressionFormat.SEVEN_ZIP: ".7z",
    CompressionFormat.WUA: ".wua",
}

# MAME and FBNeo only find `game.zip`, so the name has to match the type.
_ARCHIVE_SUFFIX = {"7z": ".7z", "zip": ".zip"}
_CSO_SUFFIX = {"cso1": ".cso", "cso2": ".cso", "zso": ".zso", "dax": ".dax"}

# The extension says what is inside, for opening it later.
_Z3DS_SUFFIX = {".cci": ".zcci", ".3ds": ".zcci", ".cia": ".zcia",
                ".cxi": ".zcxi", ".3dsx": ".z3dsx"}
_NSZ_SUFFIX = {".xci": ".xcz", ".nsp": ".nsz"}


def suggest_output_path(
    input_path: Path,
    target: CompressionFormat,
    mode: ConversionMode = ConversionMode.COMPRESS,
    options: dict | None = None,
) -> Path:
    """Default path of the result, next to the input.

    `options` can change the extension, as with 7z and ZIP.
    """
    if mode == ConversionMode.MOVE:
        return input_path
    if mode == ConversionMode.DECOMPRESS:
        return _decompressed_path(input_path, target, options)

    options = options or {}
    ext = input_path.suffix.lower()
    if target == CompressionFormat.NDS_TRIM:
        # ndstrim edits the cart itself.
        return input_path
    if target == CompressionFormat.DEC_3DS:
        out_ext = ".cia" if ext == ".cia" else ".cci"
        return input_path.with_name(f"{input_path.stem}-decrypted{out_ext}")
    if target == CompressionFormat.Z3DS:
        return input_path.with_suffix(_Z3DS_SUFFIX.get(ext, ".z3ds"))
    if target == CompressionFormat.NSZ:
        return input_path.with_suffix(_NSZ_SUFFIX.get(ext, ".nsz"))
    if target == CompressionFormat.SEVEN_ZIP:
        return input_path.with_suffix(
            _ARCHIVE_SUFFIX.get(options.get("archive_type", "7z"), ".7z"))
    if target == CompressionFormat.CSO:
        return input_path.with_suffix(
            _CSO_SUFFIX.get(options.get("cso_format", "cso1"), ".cso"))
    return input_path.with_suffix(_COMPRESS_SUFFIX.get(target, ".out"))


def _decompressed_path(input_path: Path, target: CompressionFormat,
                       options: dict | None = None) -> Path:
    ext = input_path.suffix.lower()
    options = options or {}
    if target == CompressionFormat.CHD:
        # A DVD CHD comes back as one ISO.
        if options.get("chd_type") == "createdvd":
            return input_path.with_suffix(".iso")
        return input_path.with_suffix(".cue")
    if target in (CompressionFormat.RVZ, CompressionFormat.CSO):
        return input_path.with_suffix(".iso")
    if target == CompressionFormat.Z3DS:
        return input_path.with_suffix(CONTAINER_EXTENSIONS.get(ext, ".cci"))
    if target == CompressionFormat.NSZ:
        return input_path.with_suffix(".xci" if ext == ".xcz" else ".nsp")
    if target == CompressionFormat.SEVEN_ZIP:
        # Into a folder.
        return input_path.parent / input_path.stem
    return input_path.with_suffix(".out")
