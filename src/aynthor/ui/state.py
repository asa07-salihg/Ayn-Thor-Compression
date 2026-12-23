"""Save the settings between sessions.

The queue isn't saved, and neither is "delete originals", so it has to be switched on again
each time.
"""

from __future__ import annotations

import json

from PySide6.QtCore import QByteArray, QSettings

from aynthor.core.device import DeviceTarget
from aynthor.core.jobs import conflict_policy
from aynthor.core.models import CompressionFormat
from aynthor.core.presets import PresetTable
from aynthor.core.settings import FormatSettings
from aynthor.ui.theme import Mode

ORGANISATION = "AynThorCompression"
APPLICATION = "AynThorCompression"


def _store() -> QSettings:
    # With only two names, QSettings always uses the registry on Windows. The tests would
    # then clear the real settings.
    return QSettings(QSettings.defaultFormat(), QSettings.Scope.UserScope,
                     ORGANISATION, APPLICATION)


def load_mode() -> Mode:
    raw = str(_store().value("ui/theme", Mode.SYSTEM.value))
    try:
        return Mode(raw)
    except ValueError:
        return Mode.SYSTEM


def save_mode(mode: Mode) -> None:
    _store().setValue("ui/theme", mode.value)


def welcome_done() -> bool:
    raw = _store().value("ui/welcome_done", False)
    return raw if isinstance(raw, bool) else str(raw).lower() == "true"


def save_welcome_done() -> None:
    _store().setValue("ui/welcome_done", True)


def restore_geometry() -> QByteArray | None:
    value = _store().value("window/geometry")
    return value if isinstance(value, QByteArray) else None


def save(settings: FormatSettings, geometry: QByteArray) -> None:
    store = _store()
    store.setValue("window/geometry", geometry)
    store.setValue("job/output_dir", settings.output_dir)
    store.setValue("job/esde_root", settings.esde_root)
    store.setValue("job/device", json.dumps(settings.device.to_dict())
                   if settings.device is not None else "")
    store.setValue("job/on_conflict", settings.on_conflict)
    store.setValue("job/game_folders", settings.game_folders)
    store.setValue("job/show_empty_folders", settings.show_empty_folders)
    store.setValue("job/keys_path", settings.keys_path)
    # The registry only stores strings.
    store.setValue("job/options", json.dumps(
        {fmt.value: options for fmt, options in settings.options.items()}))


def load_into(settings: FormatSettings) -> None:
    """Load what was saved into `settings`. Values that can't be read are skipped."""
    store = _store()
    settings.output_dir = str(store.value("job/output_dir", ""))
    settings.esde_root = str(store.value("job/esde_root", ""))
    settings.device = _load_device(store)
    settings.on_conflict = conflict_policy(str(store.value("job/on_conflict", "skip")))
    settings.keys_path = str(store.value("job/keys_path", ""))

    raw_flag = store.value("job/game_folders", None)
    if raw_flag is None:
        # The name of this setting in 1.2, when it was only for Switch.
        raw_flag = store.value("job/switch_subdirs", False)
    settings.game_folders = (
        raw_flag if isinstance(raw_flag, bool) else str(raw_flag).lower() == "true")

    raw_empty = store.value("job/show_empty_folders", False)
    settings.show_empty_folders = (
        raw_empty if isinstance(raw_empty, bool) else str(raw_empty).lower() == "true")

    settings.options = _load_options(store)


def save_presets(presets: PresetTable) -> None:
    """Save only the changed presets, so the others follow new defaults."""
    _store().setValue("presets/overrides", json.dumps(presets.overrides()))


def load_presets_into(presets: PresetTable) -> None:
    raw = _store().value("presets/overrides", "")
    if not raw:
        return
    try:
        stored = json.loads(str(raw))
    except (TypeError, ValueError):
        return
    if isinstance(stored, dict):
        presets.apply_overrides(stored)


def _load_options(store: QSettings) -> dict[CompressionFormat, dict]:
    raw = store.value("job/options", "")
    if not raw:
        return {}
    try:
        stored = json.loads(str(raw))
    except (TypeError, ValueError):
        return {}

    options: dict[CompressionFormat, dict] = {}
    for key, value in stored.items():
        try:
            fmt = CompressionFormat(key)
        except ValueError:
            continue  # a format that no longer exists
        if isinstance(value, dict):
            options[fmt] = value
    return options


def _load_device(store: QSettings) -> DeviceTarget | None:
    raw = store.value("job/device", "")
    if not raw:
        return None
    try:
        return DeviceTarget.from_dict(json.loads(str(raw)))
    except (TypeError, ValueError):
        return None
