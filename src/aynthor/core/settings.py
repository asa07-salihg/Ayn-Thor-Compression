"""The user's choices. `ui.state` saves them between sessions."""

from __future__ import annotations

from dataclasses import dataclass, field

from aynthor.core.device.fs import DeviceTarget
from aynthor.core.models import CompressionFormat


@dataclass
class FormatSettings:
    output_dir: str = ""

    # The ES-DE ROMs folder. A row with a known platform goes into that platform's folder
    # here, and the others use `output_dir`.
    esde_root: str = ""

    # A handheld on USB, used instead of `esde_root`. It has no path, so games are converted
    # into `staging_dir` first and then sent.
    device: DeviceTarget | None = None
    staging_dir: str = ""

    # skip, overwrite or rename.
    on_conflict: str = "skip"

    delete_source: bool = False

    # Put each game in a folder named after its main file, such as `psx/Game.chd/Game.chd`.
    # ES-DE shows that folder as one game.
    game_folders: bool = False

    # Show empty platform and game folders in the queue, as places to drop files.
    show_empty_folders: bool = False

    keys_path: str = ""

    # Saved options per format, exactly as its settings page returns them.
    options: dict[CompressionFormat, dict] = field(default_factory=dict)

    def for_format(self, fmt: CompressionFormat | None) -> dict:
        if fmt is None:
            return {}
        return dict(self.options.get(fmt, {}))

    @property
    def has_destination(self) -> bool:
        return bool(self.device or self.esde_root or self.output_dir)
