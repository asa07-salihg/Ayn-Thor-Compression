"""Where the app runs from, and copying the bundled tools out of it.

A PyInstaller one-file build unpacks into a temporary folder that is deleted on exit, so the
tools are copied to `tools/` next to the exe.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

# The rest of that folder belongs to Python and Qt.
_TOOL_SUFFIXES = {".exe", ".dll", ".bin"}


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_root() -> Path:
    """The folder with the exe, or the project root when run from source."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[3]


def bundle_dir() -> Path | None:
    """PyInstaller's temporary folder, or None when run from source."""
    if not is_frozen():
        return None
    meipass = getattr(sys, "_MEIPASS", None)
    return Path(meipass) if meipass else None


def ensure_tools_extracted() -> Path:
    """Copy missing tools next to the exe and return that folder."""
    dest = app_root() / "tools"
    try:
        dest.mkdir(parents=True, exist_ok=True)
    except OSError:
        from aynthor.core.system import app_data_dir

        dest = app_data_dir() / "tools"
        dest.mkdir(parents=True, exist_ok=True)

    bundle = bundle_dir()
    source = (bundle / "tools") if bundle else None
    if source is None or not source.is_dir():
        return dest

    for item in source.iterdir():
        if not item.is_file() or item.suffix.lower() not in _TOOL_SUFFIXES:
            continue
        target = dest / item.name
        # An existing copy may be newer than the bundled one.
        if target.is_file():
            continue
        try:
            shutil.copy2(item, target)
        except OSError:
            continue
    return dest
