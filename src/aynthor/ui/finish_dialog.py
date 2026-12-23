"""The summary after a run."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from aynthor.core.text import counted, human_size


def summary_lines(done: int, failed: int, skipped: int, saved: int) -> list[str]:
    """The sentences to show, in order."""
    lines = [f"{counted(done, 'game')} done."]
    if saved > 0:
        lines[0] += f" You saved {human_size(saved)}."
    if failed:
        lines.append(f"{failed} didn't work.")
    if skipped:
        lines.append(f"{skipped} skipped.")
    return lines


class FinishDialog(QDialog):
    SHOW_FAILURES = "failures"
    OPEN_FOLDER = "folder"

    def __init__(self, done: int, failed: int, skipped: int, saved: int,
                 folder: Path | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Finished")
        self.setMinimumWidth(440)
        self.choice = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(10)

        heading = QLabel("All done" if not failed else "Finished, with problems")
        heading.setProperty("role", "title")
        layout.addWidget(heading)

        self.lines = summary_lines(done, failed, skipped, saved)
        self.body = QLabel("\n".join(self.lines))
        self.body.setWordWrap(True)
        layout.addWidget(self.body)

        if folder is not None:
            where = QLabel(f"Your games are in {folder}")
            where.setWordWrap(True)
            where.setProperty("role", "second")
            layout.addWidget(where)

        buttons = QHBoxLayout()
        buttons.addStretch()
        self.failures_button: QPushButton | None = None
        if failed:
            self.failures_button = QPushButton("Show what went wrong")
            self.failures_button.clicked.connect(lambda: self._choose(self.SHOW_FAILURES))
            buttons.addWidget(self.failures_button)
        self.folder_button: QPushButton | None = None
        if folder is not None:
            self.folder_button = QPushButton("Open folder")
            self.folder_button.setProperty("accent", True)
            self.folder_button.clicked.connect(lambda: self._choose(self.OPEN_FOLDER))
            buttons.addWidget(self.folder_button)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        layout.addLayout(buttons)

    def _choose(self, choice: str) -> None:
        self.choice = choice
        self.accept()
