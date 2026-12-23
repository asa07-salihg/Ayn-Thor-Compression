"""The About window: version, links, and the licences of the tools."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from aynthor import PROJECT_URL, SUPPORT_URL, __version__
from aynthor.core.tools.manifest import INSTALLABLE


class AboutDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("About Ayn Thor Compression")
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 12)
        layout.setSpacing(10)

        title = QLabel(f"Ayn Thor Compression {__version__}")
        title.setProperty("role", "title")
        layout.addWidget(title)

        summary = QLabel(
            "Compresses your games and sends them to your handheld. The converting is done "
            "by the programs below.<br><br>"
            f'<a href="{PROJECT_URL}">{PROJECT_URL}</a><br>'
            f'<a href="{SUPPORT_URL}">Buy me a coffee</a>'
        )
        summary.setWordWrap(True)
        summary.setOpenExternalLinks(True)
        summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        layout.addWidget(summary)

        credits = QLabel(self._credits_html())
        credits.setWordWrap(True)
        credits.setOpenExternalLinks(True)
        credits.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        credits.setProperty("role", "second")
        layout.addWidget(credits)

        legal = QLabel(
            "No games or keys are included. Switch games need the keys from your own Switch."
        )
        legal.setWordWrap(True)
        legal.setProperty("role", "third")
        layout.addWidget(legal)

        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        box.rejected.connect(self.reject)
        box.accepted.connect(self.accept)
        layout.addWidget(box)

    @staticmethod
    def _credits_html() -> str:
        rows = "<br>".join(
            f'&nbsp;&nbsp;<a href="{spec.homepage}">{spec.label}</a> - {spec.license}'
            for spec in INSTALLABLE
        )
        return f"<b>Programs</b><br>{rows}"
