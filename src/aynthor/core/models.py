"""Types shared by `core` and `ui`."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path


class CompressionFormat(str, Enum):
    """A format the app can write.

    It's a `str` so it survives being stored in Qt item data.
    """

    CHD = "chd"
    RVZ = "rvz"
    CSO = "cso"
    Z3DS = "z3ds"
    NDS_TRIM = "nds_trim"
    NSZ = "nsz"
    SEVEN_ZIP = "7z"
    WUA = "wua"
    DEC_3DS = "3ds_dec"


class ConversionMode(str, Enum):
    """COMPRESS makes the platform's format, DECOMPRESS undoes that, and MOVE copies the file
    as it is.
    """

    COMPRESS = "compress"
    DECOMPRESS = "decompress"
    MOVE = "move"


@dataclass
class ConversionJob:
    """One file for one converter. `options` holds that converter's own flags."""

    input_path: Path
    output_path: Path
    format: CompressionFormat
    options: dict = field(default_factory=dict)
    # The ROM inside `input_path`, when that is an archive.
    member: str = ""
    # Path on the device, relative to its ROMs folder. Empty for a local job.
    remote: str = ""
    status: str = "pending"
    message: str = ""
    input_size: int = 0
    output_size: int = 0


@dataclass
class QueueItem:
    """One row of the queue."""

    path: Path
    format: CompressionFormat | None
    mode: ConversionMode
    output: Path
    tool_options: dict | None = None
    # ES-DE folder name, such as `psx`.
    platform: str = ""
    game_group: str = ""
    content_type: str = ""
    # The ROM inside `path`, when that is an archive.
    member: str = ""
    # Size to show. 0 means it isn't known.
    source_bytes: int = 0
    # Text for the File column. The file name is used when it's empty.
    label: str = ""
    status: str = "Ready"
    message: str = ""

    @property
    def source_name(self) -> str:
        """The name the output is based on."""
        return self.member.rsplit("/", 1)[-1] if self.member else self.path.name

    @property
    def display_name(self) -> str:
        base = self.label or self.path.name
        return f"{base} [{self.source_name}]" if self.member else base
