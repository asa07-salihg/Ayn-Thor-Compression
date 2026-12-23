"""The settings page for each format, and the general one."""

from __future__ import annotations

from collections.abc import Iterable
from typing import ClassVar, TypeAlias

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from aynthor.core.device import DeviceTarget
from aynthor.core.formats import format_info
from aynthor.core.models import CompressionFormat
from aynthor.core.settings import FormatSettings
from aynthor.ui.destination import DestinationDialog, describe

Choices: TypeAlias = Iterable[tuple[str, object]]
Field: TypeAlias = QComboBox | QCheckBox | QLineEdit | dict[str, QCheckBox]

_THREADS = (1, 2, 3, 4, 6, 8, 12, 16, 24, 32)
_ZSTD_LEVELS = range(1, 23)


def _numbers(values: Iterable[int]) -> list[tuple[str, object]]:
    return [(str(value), value) for value in values]


def _sizes(first: int, last: int) -> list[tuple[str, object]]:
    """Powers of two from `first` to `last` bytes."""
    found: list[tuple[str, object]] = []
    size = first
    while size <= last:
        found.append((f"{size >> 20} MB" if size >= 1 << 20 else f"{size >> 10} KB", size))
        size *= 2
    return found


def _auto(choices: Choices, label: str = "Auto") -> list[tuple[str, object]]:
    return [(label, 0), *choices]


class FormatPanel(QWidget):
    """The options of one format. `build` adds a field for each of them."""

    changed = Signal()

    def __init__(self, fmt: CompressionFormat) -> None:
        super().__init__()
        self._fields: dict[str, Field] = {}

        self.form = QFormLayout(self)
        self.form.setContentsMargins(0, 2, 0, 2)
        self.form.setSpacing(8)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self.form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        self.add_note(format_info(fmt).notes)

        self.build()
        self._defaults = self.options()

    def build(self) -> None:
        raise NotImplementedError

    def add_note(self, text: str) -> None:
        note = QLabel(text)
        note.setObjectName("hintLabel")
        note.setWordWrap(True)
        self.form.addRow(note)

    def add_choice(self, key: str, label: str, choices: Choices,
                   default: object = None) -> QComboBox:
        combo = QComboBox()
        for text, value in choices:
            combo.addItem(text, value)
        combo.setCurrentIndex(max(0, combo.findData(default)))
        # The window shouldn't get wider because of one long choice.
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(6)
        combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        combo.currentIndexChanged.connect(self.changed)
        self._fields[key] = combo
        self.form.addRow(label, combo)
        return combo

    def add_check(self, key: str, text: str, tip: str = "", checked: bool = False) -> QCheckBox:
        box = QCheckBox(text)
        box.setToolTip(tip)
        box.setChecked(checked)
        box.toggled.connect(self.changed)
        self._fields[key] = box
        self.form.addRow("", box)
        return box

    def add_checks(self, key: str, label: str, names: Iterable[str],
                   checked: Iterable[str]) -> dict[str, QCheckBox]:
        """A group of checkboxes. The value is the list of names that are checked."""
        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(2)
        boxes: dict[str, QCheckBox] = {}
        for index, name in enumerate(names):
            box = boxes[name] = QCheckBox(name)
            box.setChecked(name in checked)
            box.toggled.connect(self.changed)
            grid.addWidget(box, index // 3, index % 3)
        self._fields[key] = boxes
        self.form.addRow(label, holder)
        return boxes

    def add_file(self, key: str, label: str, placeholder: str, file_filter: str) -> QLineEdit:
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        edit.setReadOnly(True)
        edit.textChanged.connect(self.changed)

        def browse() -> None:
            path, _ = QFileDialog.getOpenFileName(
                self, f"Choose {label.rstrip(':')}", "", file_filter)
            if path:
                edit.setText(path)

        button = QPushButton("Choose...")
        button.clicked.connect(browse)
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(edit)
        row.addWidget(button)
        self._fields[key] = edit
        self.form.addRow(label, holder)
        return edit

    def options(self) -> dict:
        return {key: _value(field) for key, field in self._fields.items()}

    def load(self, options: dict) -> None:
        """Show these options, and the default for any that are missing."""
        was_blocked = self.blockSignals(True)
        for key, field in self._fields.items():
            _set_value(field, options.get(key, self._defaults[key]))
        self.blockSignals(was_blocked)
        self.changed.emit()


def _value(field: Field) -> object:
    if isinstance(field, dict):
        return [name for name, box in field.items() if box.isChecked()]
    if isinstance(field, QComboBox):
        return field.currentData()
    if isinstance(field, QCheckBox):
        return field.isChecked()
    return field.text().strip()


def _set_value(field: Field, value: object) -> None:
    if isinstance(field, dict):
        chosen = value if isinstance(value, list) else []
        for name, box in field.items():
            box.setChecked(name in chosen)
    elif isinstance(field, QComboBox):
        index = field.findData(value)
        if index >= 0:
            field.setCurrentIndex(index)
    elif isinstance(field, QCheckBox):
        field.setChecked(bool(value))
    else:
        field.setText(str(value or ""))


class ChdPanel(FormatPanel):
    def build(self) -> None:
        self.add_choice("chd_type", "CHD type:", [
            ("Auto", "auto"),
            ("CD (PS1, Dreamcast)", "createcd"),
            ("DVD (PS2, PSP)", "createdvd"),
            ("Hard disk", "createhd"),
            ("Raw", "createraw"),
        ])
        self.codec_boxes = self.add_checks(
            "codecs", "Codec:", ("zlib", "zstd", "lzma", "flac", "huff"), checked=("zlib",))
        self.no_compression = self.add_check(
            "no_compression", "No compression",
            "Makes a CHD without compressing anything (chdman -c none).")
        self.add_choice("hunk_size", "Hunk:", _auto(_numbers(
            (512, 1024, 2048, 4096, 8192, 16384, 19584, 32768))))
        self.add_choice("num_processors", "CPU:", _auto(_numbers(_THREADS)))

    def options(self) -> dict:
        options = super().options()
        options["codecs"] = options["codecs"][:4]   # chdman's limit
        return options


class RvzPanel(FormatPanel):
    def build(self) -> None:
        self.out_fmt = self.add_choice("out_fmt", "Output format:", [
            (name.upper(), name) for name in ("rvz", "wia", "gcz", "iso")])
        self.codec = self.add_choice("codec", "Codec:", [
            (name, name) for name in ("zstd", "bzip2", "lzma", "lzma2", "none")])
        self.level = self.add_choice("level", "Level:", _numbers(_ZSTD_LEVELS), 5)
        self.block = self.add_choice("block_size", "Block size:", _sizes(1 << 15, 1 << 21), 1 << 17)
        self.add_check(
            "scrub", "Scrub junk data",
            "Replaces the padding on the disc with zeros (DolphinTool -s).\n"
            "The file gets smaller, but it no longer matches a Redump hash.")
        for combo in (self.out_fmt, self.codec):
            combo.currentIndexChanged.connect(self._refresh)

    def _refresh(self) -> None:
        output = self.out_fmt.currentData()
        has_codec = output in ("rvz", "wia")
        self.codec.setEnabled(has_codec)
        self.level.setEnabled(has_codec and self.codec.currentData() != "none")
        self.block.setEnabled(output != "iso")


class CsoPanel(FormatPanel):
    def build(self) -> None:
        self.add_choice("cso_format", "Format:", [
            (name, name) for name in ("cso1", "cso2", "zso", "dax")])
        self.add_checks(
            "methods", "Methods:",
            ("zlib", "zopfli", "7zdeflate", "lz4", "lz4brute", "libdeflate"),
            checked=("zlib", "7zdeflate"))
        self.add_check("fast", "Fast mode",
                       "Tries one method per block instead of all of them (maxcso --fast).")
        self.add_choice("block_size", "Block size:", _auto(_sizes(1 << 11, 1 << 16)))
        self.add_choice("threads", "Threads:", _auto(_numbers(_THREADS)))


class Z3dsPanel(FormatPanel):
    def build(self) -> None:
        self.add_note("The level is only used by rom-converto. z3ds_compress has its own.")
        self.add_choice("level", "Level:", _auto(_numbers(_ZSTD_LEVELS), "Default"))
        self.add_check(
            "allow_encrypted", "Allow encrypted games",
            "Compresses a game that is still encrypted. It will be about as big as before.")


class NdsTrimPanel(FormatPanel):
    def build(self) -> None:
        self.add_note("Nothing to configure. The game's header says where it ends, and the "
                      "rest is cut off.")


class NszPanel(FormatPanel):
    def build(self) -> None:
        self.add_choice("level", "Level:", _numbers(_ZSTD_LEVELS), 18)
        self.comp_mode = self.add_choice("comp_mode", "Type:", [
            ("Auto", "auto"), ("Block", "block"), ("Solid", "solid")])
        self.add_check("long", "Long distance mode",
                       "Smaller files, but it needs much more memory (nsz -L).")
        self.block = self.add_choice(
            "bs_exp", "Block size:",
            [(text, 14 + index) for index, (text, _) in enumerate(_sizes(1 << 14, 1 << 24))], 20)
        self.add_choice("threads", "Threads:", _auto(_numbers(_THREADS)))
        self.add_choice("multi", "Games at once:", _numbers((1, 2, 3, 4, 6, 8, 12, 16)), 4)
        self.keys_edit = self.add_file(
            "keys_path", "prod.keys:", "Path to prod.keys", "Switch keys (*.keys);;All files (*)")
        self.comp_mode.currentIndexChanged.connect(self._refresh)
        self._refresh()

    def _refresh(self) -> None:
        self.block.setEnabled(self.comp_mode.currentData() == "block")


class SevenZipPanel(FormatPanel):
    METHODS: ClassVar[dict[str, tuple[str, ...]]] = {
        "7z": ("LZMA2", "LZMA", "PPMd", "BZip2", "Deflate"),
        "zip": ("Deflate", "LZMA", "BZip2", "PPMd"),
    }

    def build(self) -> None:
        self.archive_type = self.add_choice(
            "archive_type", "Archive type:", [("7z", "7z"), ("ZIP", "zip")])
        self.method = self.add_choice(
            "method", "Method:", [(name, name) for name in self.METHODS["7z"]])
        self.level = self.add_choice("level", "Level:", _numbers(range(10)), 9)
        self.solid = self.add_check(
            "solid", "Solid archive", "Only for 7z. Helps if there are several ROMs in it.",
            checked=True)
        self.add_choice("threads", "Threads:", _auto(_numbers(_THREADS)))
        self.archive_type.currentIndexChanged.connect(self._refresh)

    def _refresh(self) -> None:
        kind, method = self.archive_type.currentData(), self.method.currentData()
        self.method.clear()
        for name in self.METHODS[kind]:
            self.method.addItem(name, name)
        self.method.setCurrentIndex(max(0, self.method.findData(method)))
        self.solid.setEnabled(kind == "7z")


class WuaPanel(FormatPanel):
    def build(self) -> None:
        self.add_note("The disc key is found by itself if it's next to the image and called "
                      "game.key, or has the image's name.")
        self.add_choice("level", "Level:", _auto(_numbers(_ZSTD_LEVELS), "Default (6)"))
        self.add_file("key_path", "Disc key:", "Optional", "Disc key (*.key);;All files (*)")


class Dec3dsPanel(FormatPanel):
    def build(self) -> None:
        self.add_note("A .3ds becomes a decrypted .cci, and a .cia stays a .cia.")
        self.add_check(
            "to_cci", "Turn games in .cia files into .cci",
            "A .cci is better for compressing to ZCCI. Updates, DLC and demos stay .cia.")


PANEL_TYPES: dict[CompressionFormat, type[FormatPanel]] = {
    CompressionFormat.CHD: ChdPanel,
    CompressionFormat.RVZ: RvzPanel,
    CompressionFormat.CSO: CsoPanel,
    CompressionFormat.Z3DS: Z3dsPanel,
    CompressionFormat.NDS_TRIM: NdsTrimPanel,
    CompressionFormat.NSZ: NszPanel,
    CompressionFormat.SEVEN_ZIP: SevenZipPanel,
    CompressionFormat.WUA: WuaPanel,
    CompressionFormat.DEC_3DS: Dec3dsPanel,
}


class FormatPanels(QObject):
    """One panel per format."""

    format_changed = Signal(object)  # CompressionFormat

    def __init__(self) -> None:
        super().__init__()
        self._panels: dict[CompressionFormat, FormatPanel] = {}
        for fmt, panel_type in PANEL_TYPES.items():
            panel = panel_type(fmt)
            panel.changed.connect(lambda f=fmt: self.format_changed.emit(f))
            self._panels[fmt] = panel

    def panel(self, fmt: CompressionFormat) -> FormatPanel:
        return self._panels[fmt]

    def all_options(self) -> dict[CompressionFormat, dict]:
        return {fmt: panel.options() for fmt, panel in self._panels.items()}

    def load(self, stored: dict[CompressionFormat, dict]) -> None:
        for fmt, options in stored.items():
            self._panels[fmt].load(options)


class GeneralPanel(QWidget):
    """Settings that apply to every format."""

    def __init__(self) -> None:
        super().__init__()
        layout = QFormLayout(self)
        layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        intro = QLabel(
            "Where finished games go, and what happens to the originals. Everything "
            "under Advanced on the left is optional.")
        intro.setWordWrap(True)
        intro.setProperty("role", "second")
        layout.addRow(intro)

        self._device: DeviceTarget | None = None
        self._esde_root = ""
        where_row = QWidget()
        where_layout = QHBoxLayout(where_row)
        where_layout.setContentsMargins(0, 0, 0, 0)
        where_layout.setSpacing(6)
        self.destination_label = QLabel()
        self.destination_label.setWordWrap(True)
        self.destination_label.setToolTip(
            "A handheld over USB, a ROMs folder on this PC or an SD card, or next to\n"
            "the original files. Each finished game goes into the folder for its\n"
            "console, such as psx or switch. The Platform column decides which.")
        change = QPushButton("Change...")
        change.clicked.connect(self._choose_destination)
        where_layout.addWidget(self.destination_label, stretch=1)
        where_layout.addWidget(change)
        layout.addRow("Games go to:", where_row)

        out_row = QWidget()
        out_layout = QHBoxLayout(out_row)
        out_layout.setContentsMargins(0, 0, 0, 0)
        out_layout.setSpacing(6)
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("Not set")
        self.output_edit.setReadOnly(True)
        self.output_edit.setToolTip(
            "Used when no ROMs folder is set, and for files whose console isn't known.\n"
            "Leave it empty to save next to the original files.")
        browse = QPushButton("Choose...")
        browse.clicked.connect(self._pick_output)
        clear = QPushButton("Clear")
        clear.clicked.connect(lambda: self.output_edit.setText(""))
        out_layout.addWidget(self.output_edit, stretch=1)
        out_layout.addWidget(browse)
        out_layout.addWidget(clear)
        layout.addRow("Other output folder:", out_row)

        self.conflict_combo = QComboBox()
        self.conflict_combo.addItem("Skip it (recommended)", "skip")
        self.conflict_combo.addItem("Replace it", "overwrite")
        self.conflict_combo.addItem("Keep both", "rename")
        self.conflict_combo.setToolTip(
            "With Skip, games that are already converted aren't converted again.")
        layout.addRow("If the file is already there:", self.conflict_combo)

        self.game_folders = QCheckBox("Put each game in its own folder")
        self.game_folders.setToolTip(
            "Saves Game.chd inside a folder that is also called Game.chd. ES-DE\n"
            "shows that folder as one game, and updates, DLC and extra discs sit\n"
            "next to it.")
        layout.addRow("", self.game_folders)

        self.show_empty_folders = QCheckBox("Show empty folders in the queue")
        self.show_empty_folders.setToolTip(
            "Shows psx, snes and so on even if there's nothing in them, so you can drop\n"
            "files there. If the queue is already filled, add the folder again.")
        layout.addRow("", self.show_empty_folders)

        self.delete_source = QCheckBox("Delete the original after it converts")
        self.delete_source.setToolTip(
            "This is off again the next time you start the app. You're asked before a\n"
            "run starts, and an original is only deleted once its converted file exists.")
        layout.addRow("", self.delete_source)

    def _pick_output(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Choose an output folder")
        if path:
            self.output_edit.setText(path)

    def _choose_destination(self) -> None:
        scratch = FormatSettings(output_dir=self.output_edit.text().strip(),
                                 esde_root=self._esde_root, device=self._device)
        if DestinationDialog(scratch, self).exec() == QDialog.DialogCode.Accepted:
            self.set_destination(scratch.device, scratch.esde_root)

    def set_destination(self, device: DeviceTarget | None, esde_root: str) -> None:
        self._device = device
        self._esde_root = esde_root
        self.destination_label.setText(describe(FormatSettings(
            esde_root=esde_root, device=device,
            output_dir=self.output_edit.text().strip())))

    def load(self, settings: FormatSettings) -> None:
        self.output_edit.setText(settings.output_dir)
        self.set_destination(settings.device, settings.esde_root)
        index = self.conflict_combo.findData(settings.on_conflict)
        if index >= 0:
            self.conflict_combo.setCurrentIndex(index)
        self.game_folders.setChecked(settings.game_folders)
        self.show_empty_folders.setChecked(settings.show_empty_folders)
        self.delete_source.setChecked(settings.delete_source)

    def apply_to(self, settings: FormatSettings) -> None:
        settings.output_dir = self.output_edit.text().strip()
        settings.esde_root = self._esde_root
        settings.device = self._device
        settings.on_conflict = self.conflict_combo.currentData()
        settings.game_folders = self.game_folders.isChecked()
        settings.show_empty_folders = self.show_empty_folders.isChecked()
        settings.delete_source = self.delete_source.isChecked()
