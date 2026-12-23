"""The Platform presets page: what each console's games become."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from aynthor.core.formats import FORMAT_CATALOG
from aynthor.core.models import CompressionFormat
from aynthor.core.presets import Preset, PresetTable
from aynthor.core.text import human_size
from aynthor.ui.option_panels import PANEL_TYPES, FormatPanel

_CHD_TYPES = {"auto": "CD or DVD", "createcd": "CD", "createdvd": "DVD",
              "createhd": "hard disk", "createraw": "raw"}
# How an option is written in the table. Options that aren't here are left out.
_WORDS: dict[str, Callable[[Any], str]] = {
    "chd_type": lambda value: _CHD_TYPES.get(value, value),
    "out_fmt": lambda value: value.upper(),
    "archive_type": lambda value: value.upper() if value == "zip" else value,
    "cso_format": lambda value: value,
    "codec": lambda value: value,
    "codecs": ", ".join,
    "methods": ", ".join,
    "method": lambda value: value,
    "level": lambda value: f"level {value}",
    "hunk_size": lambda value: f"{human_size(value)} blocks",
    "block_size": lambda value: f"{human_size(value)} blocks",
    "threads": lambda value: f"{value} threads",
    "num_processors": lambda value: f"{value} cores",
    "no_compression": lambda _value: "not compressed",
    "scrub": lambda _value: "without padding",
    "to_cci": lambda _value: "as .cci",
    "allow_encrypted": lambda _value: "encrypted too",
}


def describe(options: dict) -> str:
    """The preset's options in one line."""
    parts = [words(options[key]) for key, words in _WORDS.items() if options.get(key)]
    return ", ".join(parts) if parts else "The program's own settings"


class PresetsPage(QWidget):
    changed = Signal()

    COL_PLATFORM, COL_FORMAT, COL_SETTINGS = range(3)

    def __init__(self, presets: PresetTable) -> None:
        super().__init__()
        self.presets = presets
        self._loading = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        intro = QLabel(
            "What the games of each console become. Pick a console to change its settings.")
        intro.setWordWrap(True)
        intro.setProperty("role", "second")
        layout.addWidget(intro)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Console", "Becomes", "Settings"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setFrameShape(QFrame.Shape.NoFrame)
        self.table.verticalHeader().setDefaultSectionSize(34)
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionResizeMode(self.COL_PLATFORM, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(self.COL_FORMAT, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(self.COL_SETTINGS, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(self.COL_PLATFORM, 180)
        self.table.setColumnWidth(self.COL_FORMAT, 150)
        for column in range(self.table.columnCount()):
            self.table.horizontalHeaderItem(column).setTextAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.setMinimumHeight(240)
        self.table.currentCellChanged.connect(lambda row, *_: self._show_panel(row))
        layout.addWidget(self.table)

        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setProperty("role", "third")
        layout.addWidget(self.note)

        self.panels = QStackedWidget()
        self._panels: dict[CompressionFormat, FormatPanel] = {}
        for fmt, panel_type in PANEL_TYPES.items():
            panel = panel_type(fmt)
            panel.changed.connect(lambda f=fmt: self._on_panel_changed(f))
            self._panels[fmt] = panel
            self.panels.addWidget(panel)
        layout.addWidget(self.panels)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.reset_one = QPushButton("Reset this console")
        self.reset_one.clicked.connect(self._reset_current)
        reset_all = QPushButton("Reset all")
        reset_all.setToolTip("Use the original settings for every console again.")
        reset_all.clicked.connect(self._reset_all)
        buttons.addWidget(self.reset_one)
        buttons.addWidget(reset_all)
        buttons.addStretch()
        layout.addLayout(buttons)

        self.reload()

    def reload(self) -> None:
        self._loading = True
        current = self.table.currentRow()
        self.table.setRowCount(0)

        for preset in self.presets:
            row = self.table.rowCount()
            self.table.insertRow(row)

            modified = self.presets.is_modified(preset.platform)
            name = QTableWidgetItem(f"{preset.label}   *" if modified else preset.label)
            name.setData(Qt.ItemDataRole.UserRole, preset.platform)
            name.setToolTip(f"ES-DE folder: {preset.platform}"
                            + ("\n\nChanged from the default." if modified else ""))
            self.table.setItem(row, self.COL_PLATFORM, name)

            self.table.setItem(row, self.COL_FORMAT, QTableWidgetItem())
            self.table.setCellWidget(row, self.COL_FORMAT, self._format_combo(preset.platform))

            summary = QTableWidgetItem(describe(preset.options))
            summary.setToolTip(preset.note or describe(preset.options))
            self.table.setItem(row, self.COL_SETTINGS, summary)

        self._loading = False
        self.table.setCurrentCell(max(0, current), 0)
        self._show_panel(max(0, current))

    def _format_combo(self, platform: str) -> QComboBox:
        combo = QComboBox()
        for info in FORMAT_CATALOG:
            combo.addItem(info.label, info.format.value)
        preset = self.presets.get(platform)
        if preset is not None:
            index = combo.findData(preset.format.value)
            if index >= 0:
                combo.setCurrentIndex(index)
        combo.currentIndexChanged.connect(
            lambda _i, p=platform, c=combo: self._on_format_changed(p, c))
        return combo

    def _preset_at(self, row: int) -> Preset | None:
        item = self.table.item(row, self.COL_PLATFORM)
        return self.presets.get(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def _current(self) -> Preset | None:
        return self._preset_at(self.table.currentRow())

    def _show_panel(self, row: int) -> None:
        preset = self._preset_at(row)
        if preset is None:
            self.panels.setVisible(False)
            self.reset_one.setEnabled(False)
            self.note.clear()
            return

        panel = self._panels[preset.format]
        was_loading, self._loading = self._loading, True
        panel.load(preset.options)
        self._loading = was_loading

        self.panels.setCurrentWidget(panel)
        self.panels.setVisible(True)
        self.reset_one.setEnabled(self.presets.is_modified(preset.platform))
        self.reset_one.setText(f"Reset {preset.label}")

        self.note.setText(preset.note)
        self.note.setVisible(bool(preset.note))

    def _on_panel_changed(self, fmt: CompressionFormat) -> None:
        if self._loading:
            return
        preset = self._current()
        if preset is None or preset.format != fmt:
            return
        self.presets.set_options(preset.platform, self._panels[fmt].options())
        self._refresh_row(self.table.currentRow())
        self.changed.emit()

    def _on_format_changed(self, platform: str, combo: QComboBox) -> None:
        if self._loading:
            return
        self.presets.set_format(platform, CompressionFormat(combo.currentData()))
        self._refresh_row(self.table.currentRow())
        self._show_panel(self.table.currentRow())
        self.changed.emit()

    def _refresh_row(self, row: int) -> None:
        preset = self._preset_at(row)
        if preset is None:
            return
        modified = self.presets.is_modified(preset.platform)
        self.table.item(row, self.COL_PLATFORM).setText(
            f"{preset.label}   *" if modified else preset.label)
        self.table.item(row, self.COL_SETTINGS).setText(describe(preset.options))
        self.reset_one.setEnabled(modified)

    def _reset_current(self) -> None:
        preset = self._current()
        if preset is None:
            return
        self.presets.reset(preset.platform)
        self.reload()
        self.changed.emit()

    def _reset_all(self) -> None:
        self.presets.reset()
        self.reload()
        self.changed.emit()
