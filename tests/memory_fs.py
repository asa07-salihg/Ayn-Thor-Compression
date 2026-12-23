"""A device that is only in memory, for the tests that send games."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from aynthor.core.device.fs import Cancelled, DeviceError, Entry, Progress, SendCancelled, key


@dataclass
class _Node:
    name: str
    is_dir: bool
    data: bytes = b""
    children: dict[str, _Node] = field(default_factory=dict)


class MemoryFS:
    """A device in memory with room for `capacity` bytes."""

    def __init__(self, label: str = "Test device", capacity: int = 1 << 40) -> None:
        self._label = label
        self.capacity = capacity
        self.root = _Node("", True)
        self.uploads: list[PurePosixPath] = []
        self.fail_after: int | None = None   # bytes, to simulate a cable pulled mid-copy

    @property
    def label(self) -> str:
        return self._label

    def _walk(self, path: PurePosixPath) -> _Node | None:
        node = self.root
        for part in path.parts:
            if part in ("/", "."):
                continue
            if not node.is_dir:
                return None
            child = node.children.get(key(part))
            if child is None:
                return None
            node = child
        return node

    def _used(self, node: _Node | None = None) -> int:
        node = node or self.root
        if not node.is_dir:
            return len(node.data)
        return sum(self._used(child) for child in node.children.values())

    def free_space(self) -> int:
        return max(0, self.capacity - self._used())

    def stat(self, path: PurePosixPath) -> Entry | None:
        node = self._walk(path)
        if node is None:
            return None
        return Entry(node.name, node.is_dir, 0 if node.is_dir else len(node.data))

    def listdir(self, path: PurePosixPath) -> list[Entry]:
        node = self._walk(path)
        if node is None or not node.is_dir:
            raise DeviceError(f"{path} is not a folder on {self.label}.")
        return [Entry(c.name, c.is_dir, 0 if c.is_dir else len(c.data))
                for c in node.children.values()]

    def mkdirs(self, path: PurePosixPath) -> None:
        node = self.root
        for part in path.parts:
            if part in ("/", "."):
                continue
            child = node.children.get(key(part))
            if child is None:
                child = _Node(part, True)
                node.children[key(part)] = child
            elif not child.is_dir:
                raise DeviceError(f"{part} is a file on {self.label}, not a folder.")
            node = child

    def write(self, path: PurePosixPath, data: bytes) -> None:
        """Add a file directly."""
        self.mkdirs(path.parent)
        parent = self._walk(path.parent)
        assert parent is not None
        parent.children[key(path.name)] = _Node(path.name, False, data)

    def read(self, path: PurePosixPath) -> bytes:
        node = self._walk(path)
        if node is None or node.is_dir:
            raise DeviceError(f"{path} is not a file on {self.label}.")
        return node.data

    def upload(self, local: Path, path: PurePosixPath,
               on_progress: Progress | None = None,
               cancelled: Cancelled | None = None) -> None:
        parent = self._walk(path.parent)
        if parent is None or not parent.is_dir:
            raise DeviceError(f"{path.parent} is not a folder on {self.label}.")
        if key(path.name) in parent.children:
            raise DeviceError(f"{path.name} is already on {self.label}.")
        data = local.read_bytes()
        if len(data) > self.free_space():
            raise DeviceError(f"{self.label} is full.")
        if cancelled is not None and cancelled():
            raise SendCancelled("Stopped before the file was sent.")
        if self.fail_after is not None and len(data) > self.fail_after:
            # Like a real device, it keeps nothing of a file that was cut off.
            raise DeviceError(f"{self.label} stopped responding.")
        if on_progress is not None:
            on_progress(50)
            on_progress(100)
        parent.children[key(path.name)] = _Node(path.name, False, data)
        self.uploads.append(path)

    def remove(self, path: PurePosixPath) -> None:
        parent = self._walk(path.parent)
        if parent is None or key(path.name) not in parent.children:
            raise DeviceError(f"{path} is not on {self.label}.")
        del parent.children[key(path.name)]
