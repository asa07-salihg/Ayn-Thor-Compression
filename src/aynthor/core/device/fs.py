"""What the app needs from a device, and which folder on it to use."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol

# As in Explorer's address bar.
BREADCRUMB = "\u203a"

Progress = Callable[[int], None]
Cancelled = Callable[[], bool]


class DeviceError(OSError):
    """The message can be shown as it is."""


class SendCancelled(DeviceError):
    """Stopped by the user while sending."""


@dataclass(frozen=True)
class Entry:
    name: str
    is_dir: bool
    size: int = 0


@dataclass(frozen=True)
class DeviceTarget:
    """The folder on a device where games go.

    Windows can give a device a new id on another USB port, so its name is kept too.
    """

    device_id: str
    device_name: str
    storage: str           # the storage's description, "disk" or "Internal shared storage"
    root: str = "ROMs"     # folder inside that storage, "/"-separated

    @property
    def label(self) -> str:
        parts = [self.device_name, self.storage, *PurePosixPath(self.root).parts]
        return f" {BREADCRUMB} ".join(part for part in parts if part and part != "/")

    def to_dict(self) -> dict[str, str]:
        return {"device_id": self.device_id, "device_name": self.device_name,
                "storage": self.storage, "root": self.root}

    @classmethod
    def from_dict(cls, data: object) -> DeviceTarget | None:
        if not isinstance(data, dict):
            return None
        try:
            target = cls(str(data["device_id"]), str(data["device_name"]),
                         str(data["storage"]), str(data.get("root", "ROMs")))
        except KeyError:
            return None
        if not target.device_name or not target.storage:
            return None
        return target


class DeviceFS(Protocol):
    """Files on one storage. Paths use `/` and are relative to the chosen folder."""

    @property
    def label(self) -> str: ...

    def free_space(self) -> int: ...
    def stat(self, path: PurePosixPath) -> Entry | None: ...
    def listdir(self, path: PurePosixPath) -> list[Entry]: ...
    def mkdirs(self, path: PurePosixPath) -> None: ...
    def upload(self, local: Path, path: PurePosixPath,
               on_progress: Progress | None = None,
               cancelled: Cancelled | None = None) -> None: ...
    def remove(self, path: PurePosixPath) -> None: ...


def key(name: str) -> str:
    """Names on Android storage aren't case-sensitive."""
    return name.casefold()
