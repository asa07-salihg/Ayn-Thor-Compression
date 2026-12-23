"""Find handhelds on USB and send games to them. Windows only."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from aynthor.core.device.com import IS_WINDOWS, ComError, Runtime
from aynthor.core.device.fs import (
    BREADCRUMB,
    DeviceError,
    DeviceFS,
    DeviceTarget,
    Entry,
    SendCancelled,
    key,
)

__all__ = [
    "BREADCRUMB", "DeviceError", "DeviceFS", "DeviceTarget", "Entry", "FoundDevice", "FoundStorage",
    "SendCancelled", "available", "com_thread", "open_target", "scan",
    "target_from_breadcrumb",
]

ROMS_FOLDER = "ROMs"


def available() -> bool:
    return IS_WINDOWS


@contextmanager
def com_thread() -> Iterator[Runtime]:
    """Use COM on this thread inside the `with` block."""
    from aynthor.core.device.com import Ole32

    runtime = Ole32()
    runtime.initialize()
    try:
        yield runtime
    finally:
        runtime.uninitialize()


@dataclass(frozen=True)
class FoundStorage:
    name: str
    capacity: int
    free: int
    roms: str | None      # the ROMs folder at its top level, as it is spelled there


@dataclass(frozen=True)
class FoundDevice:
    device_id: str
    name: str
    storages: tuple[FoundStorage, ...] = field(default=())
    problem: str = ""     # why it could not be opened, when it could not

    def target(self, storage: FoundStorage, root: str | None = None) -> DeviceTarget:
        return DeviceTarget(self.device_id, self.name, storage.name,
                            root or storage.roms or ROMS_FOLDER)


def target_from_breadcrumb(names: tuple[str, ...] | list[str],
                           devices: list[FoundDevice]) -> DeviceTarget | None:
    """Turn a folder picked under This PC into a target.

        ("AYN Thor", "disk", "ROMs")   that folder
        ("AYN Thor", "disk")           the ROMs folder on that storage
        ("AYN Thor",)                  the storage with a ROMs folder, SD card first

    A folder inside ROMs still means ROMs.
    """
    parts = [name for name in names if name]
    if not parts:
        return None
    device = next((item for item in devices
                   if not item.problem and item.storages
                   and key(item.name) == key(parts[0])), None)
    if device is None:
        return None
    if len(parts) == 1:
        storage = _preferred_storage(device.storages)
        if storage is None:
            return None
        return device.target(storage, storage.roms or ROMS_FOLDER)
    storage = next((item for item in device.storages if key(item.name) == key(parts[1])), None)
    if storage is None:
        return None
    return device.target(storage, _root_under_storage(parts[2:], storage.roms))


def _preferred_storage(storages: tuple[FoundStorage, ...]) -> FoundStorage | None:
    def external(storage: FoundStorage) -> bool:
        return "internal" not in storage.name.casefold()

    with_roms = [item for item in storages if item.roms and external(item)]
    if with_roms:
        return with_roms[0]
    with_roms = [item for item in storages if item.roms]
    if with_roms:
        return with_roms[0]
    outside = [item for item in storages if external(item)]
    return next(iter(outside or storages), None)


def _root_under_storage(rest: list[str], known_roms: str | None) -> str:
    if not rest:
        return known_roms or ROMS_FOLDER
    for index, part in enumerate(rest):
        if key(part) == key(ROMS_FOLDER):
            return "/".join(rest[:index + 1])
    return "/".join(rest)


def scan(runtime: Runtime) -> list[FoundDevice]:
    """All connected devices and their storages.

    One that can't be opened is listed with the reason, because usually it only has to be
    unlocked.
    """
    from aynthor.core.device.wpd import WpdDevice, WpdStorage, list_devices

    found: list[FoundDevice] = []
    for info in list_devices(runtime):
        try:
            with WpdDevice(runtime, info) as device:
                storages: list[FoundStorage] = []
                for storage in device.storages():
                    top = WpdStorage(device, storage)
                    roms = next((e.name for e in top.listdir(PurePosixPath("."))
                                 if e.is_dir and key(e.name) == key(ROMS_FOLDER)), None)
                    storages.append(FoundStorage(storage.name, storage.capacity,
                                                 storage.free, roms))
        except (DeviceError, ComError) as exc:
            found.append(FoundDevice(info.device_id, info.name, (), str(exc)))
            continue
        found.append(FoundDevice(info.device_id, info.name, tuple(storages)))
    return found


def not_connected(target: DeviceTarget) -> DeviceError:
    return DeviceError(
        f"{target.device_name} isn't connected. Plug it in with a USB cable, unlock it, "
        "and choose File transfer in the USB notification on the device.")


@contextmanager
def open_target(target: DeviceTarget, runtime: Runtime) -> Iterator[DeviceFS]:
    """Open the target folder on the device."""
    from aynthor.core.device.wpd import (
        WpdDevice,
        WpdStorage,
        list_devices,
        pick_device,
        pick_storage,
    )

    try:
        info = pick_device(list_devices(runtime), target)
    except ComError as exc:
        raise DeviceError(f"Windows could not list USB devices ({exc}).") from exc
    if info is None:
        raise not_connected(target)
    with WpdDevice(runtime, info) as device:
        storage = pick_storage(device.storages(), target.storage)
        if storage is None:
            raise DeviceError(
                f"{target.device_name} has no storage called {target.storage}. "
                "If that is the SD card, check it is in.")
        yield WpdStorage(device, storage, PurePosixPath(target.root))
