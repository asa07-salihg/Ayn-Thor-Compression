"""The lines under the queue while it runs."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

_STEPS = 1000


class _LongLabel(QLabel):
    """Shortens a long name instead of making the window wider."""

    def __init__(self) -> None:
        super().__init__()
        self.full = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def set_full(self, text: str) -> None:
        self.full = text
        self.setToolTip(text)
        self._fit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        self.setText(self.fontMetrics().elidedText(
            self.full, Qt.TextElideMode.ElideMiddle, self.width()))


class RunPanel(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "bar")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(6)

        line = QHBoxLayout()
        line.setSpacing(12)
        self.game = _LongLabel()
        line.addWidget(self.game, stretch=1)
        self.progress = QLabel()
        self.progress.setProperty("role", "second")
        line.addWidget(self.progress)
        layout.addLayout(line)

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0, _STEPS)
        layout.addWidget(self.bar)
        self.show_progress(0)

    def show_game(self, text: str) -> None:
        self.game.set_full(text)

    def show_progress(self, done: float, *more: str) -> None:
        """The bar, and a line such as `17%, about 19 min left, 946 MB saved`."""
        self.bar.setValue(int(done * _STEPS))
        self.progress.setText(", ".join([f"{int(done * 100)}%", *filter(None, more)]))
