"""Choose a folder on this PC or on a handheld."""

from __future__ import annotations

from contextlib import suppress

from PySide6.QtWidgets import QFileDialog, QWidget

from aynthor.core.device import available
from aynthor.core.win_folder import PickedFolder, win_pick_folder


def pick_folder(parent: QWidget | None, title: str) -> PickedFolder | None:
    """The chosen folder, or None if it was cancelled."""
    if available():
        # Qt's dialog can't show a handheld, but it does work if this one fails.
        with suppress(OSError):
            return win_pick_folder(int(parent.winId()) if parent is not None else 0, title)
    path = QFileDialog.getExistingDirectory(parent, title)
    return PickedFolder(path=path) if path else None
