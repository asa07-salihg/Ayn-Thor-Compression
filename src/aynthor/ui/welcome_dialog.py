"""The setup guide: install the tools, choose where games go, find the Switch keys."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from aynthor.core.esde import resolve_roms_root, usable_pc_folder
from aynthor.core.settings import FormatSettings
from aynthor.core.system import find_prod_keys
from aynthor.core.tools.manager import ToolsManager
from aynthor.core.tools.manifest import INSTALLABLE
from aynthor.ui import state
from aynthor.ui.destination import (
    Choice,
    DevicePicker,
    FolderLister,
    Scanner,
    Where,
    list_folders,
    scan_devices,
)
from aynthor.ui.folder_dialog import pick_folder
from aynthor.ui.tools_dialog import USED_FOR, InstallWorker


class WelcomeDialog(QDialog):
    def __init__(self, settings: FormatSettings, tools: ToolsManager,
                 parent: QWidget | None = None, *,
                 scanner: Scanner = scan_devices, lister: FolderLister = list_folders) -> None:
        super().__init__(parent)
        self._scanner = scanner
        self._lister = lister
        self.setWindowTitle("Setup guide")
        self.setMinimumWidth(660)
        self.settings = settings
        self.tools = tools
        self._roms: Path | None = None
        self._keys: Path | None = None
        # A handheld that's plugged in is preselected until the user picks something.
        self._suggest_device = not settings.has_destination
        self._worker: InstallWorker | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 14)
        layout.setSpacing(12)

        self.step_label = QLabel()
        self.step_label.setProperty("role", "third")
        layout.addWidget(self.step_label)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._programs_page())
        self.pages.addWidget(self._destination_page())
        self.pages.addWidget(self._keys_page())
        layout.addWidget(self.pages, stretch=1)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.skip_button = QPushButton("Skip setup")
        self.skip_button.setProperty("subtle", True)
        self.skip_button.setToolTip("You can open this guide again from More > Setup guide.")
        self.skip_button.clicked.connect(self.reject)
        buttons.addWidget(self.skip_button)
        buttons.addStretch()
        self.back_button = QPushButton("Back")
        self.back_button.clicked.connect(self.back)
        buttons.addWidget(self.back_button)
        self.next_button = QPushButton("Next")
        self.next_button.setProperty("accent", True)
        self.next_button.setDefault(True)
        self.next_button.clicked.connect(self.next_page)
        buttons.addWidget(self.next_button)
        layout.addLayout(buttons)

        self._show(0)

    def _page(self, title: str, intro: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        body = QVBoxLayout(page)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(10)
        heading = QLabel(title)
        heading.setProperty("role", "title")
        body.addWidget(heading)
        if intro:
            text = QLabel(intro)
            text.setWordWrap(True)
            text.setProperty("role", "second")
            body.addWidget(text)
        return page, body

    def _programs_page(self) -> QWidget:
        page, body = self._page(
            "Get the converter programs",
            "The converting is done by free programs from other projects. The app downloads "
            "them from there and installs them for you.")
        self.programs_status = QLabel()
        self.programs_status.setWordWrap(True)
        body.addWidget(self.programs_status)
        self.install_button = QPushButton("Install programs")
        self.install_button.setProperty("accent", True)
        self.install_button.clicked.connect(self._install)
        body.addWidget(self.install_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.programs = QGridLayout()
        self.programs.setHorizontalSpacing(18)
        self.programs.setVerticalSpacing(5)
        self.programs.setColumnStretch(1, 1)
        self._program_marks: dict[str, QLabel] = {}
        for row, spec in enumerate(INSTALLABLE):
            mark = self._program_marks[spec.key] = QLabel()
            mark.setProperty("role", "second")
            use = QLabel(USED_FOR.get(spec.key, ""))
            use.setProperty("role", "second")
            self.programs.addWidget(QLabel(spec.label), row, 0)
            self.programs.addWidget(use, row, 1)
            self.programs.addWidget(mark, row, 2)
        body.addSpacing(4)
        body.addLayout(self.programs)
        body.addSpacing(10)
        self.install_log = QPlainTextEdit()
        self.install_log.setObjectName("log")
        self.install_log.setReadOnly(True)
        self.install_log.setMaximumHeight(120)
        self.install_log.hide()
        body.addWidget(self.install_log)
        body.addStretch()
        self._refresh_programs()
        return page

    def _destination_page(self) -> QWidget:
        page, body = self._page("Where should finished games go?", "")
        self.destination_group = QButtonGroup(self)

        self.device_radio = QRadioButton("Straight onto my handheld, over USB")
        self.device_picker = DevicePicker(self._scanner, self._lister, self.settings.device)
        self.device_picker.changed.connect(self._device_changed)
        device_box = self._choice(
            self.device_radio, "", None,
            "Plug it in with a USB cable, unlock it, and choose File transfer in the "
            "USB notification. Games are converted on this PC and then sent across.",
            body=self.device_picker)

        self.roms_radio = QRadioButton("Into a ROMs folder on this PC or an SD card")
        self.roms_path = QLabel()
        roms_box = self._choice(
            self.roms_radio, "Choose the ROMs folder...", self.roms_path,
            "The folder with a folder for each console inside it (psx, snes, switch "
            "and so on). Each game goes into the folder for its console, which is "
            "created if missing.")

        beside_text = (f"In my output folder ({self.settings.output_dir})"
                       if self.settings.output_dir else "Next to the original files")
        self.beside_radio = QRadioButton(beside_text)
        beside_box = self._choice(
            self.beside_radio, "", None, "Good for freeing up space on this computer.")

        radios = ((self.device_radio, Where.DEVICE),
                  (self.roms_radio, Where.FOLDER),
                  (self.beside_radio, Where.BESIDE))
        for radio, kind in radios:
            self.destination_group.addButton(radio)
            radio.setProperty("destination", kind.value)
        for box in (device_box, roms_box, beside_box):
            body.addWidget(box)

        self.destination_hint = QLabel(
            "Choose the ROMs folder or a device first, or pick another option.")
        self.destination_hint.setProperty("role", "warn")
        body.addWidget(self.destination_hint)
        body.addStretch()

        if self.settings.device is not None:
            self.device_radio.setChecked(True)
        elif usable_pc_folder(self.settings.esde_root):
            self._roms = Path(usable_pc_folder(self.settings.esde_root))
            self.roms_radio.setChecked(True)
        elif self.settings.output_dir:
            self.beside_radio.setChecked(True)
        else:
            self.roms_radio.setChecked(True)
        self._refresh_paths()
        # Connected here because the Next button doesn't exist earlier.
        for radio, _kind in radios:
            radio.toggled.connect(lambda _on: self._update_next())
            radio.clicked.connect(self._stop_suggesting)
        return page

    def _choice(self, radio: QRadioButton, button_text: str,
                path_label: QLabel | None, hint: str, *,
                body: QWidget | None = None) -> QWidget:
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        column.addWidget(radio)
        details = QWidget()
        inner = QVBoxLayout(details)
        inner.setContentsMargins(26, 0, 0, 0)
        inner.setSpacing(4)
        if button_text and path_label is not None:
            row = QHBoxLayout()
            row.setSpacing(8)
            pick = QPushButton(button_text)
            pick.clicked.connect(self._pick)
            row.addWidget(pick)
            path_label.setProperty("role", "second")
            path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            row.addWidget(path_label, stretch=1)
            inner.addLayout(row)
        text = QLabel(hint)
        text.setWordWrap(True)
        text.setProperty("role", "third")
        inner.addWidget(text)
        if body is not None:
            inner.addWidget(body)
        column.addWidget(details)
        return box

    def _keys_page(self) -> QWidget:
        page, body = self._page(
            "Switch games (optional)",
            "Switch games can only be compressed with a prod.keys file from your own "
            "Switch. The app never downloads or shares it.")
        self.keys_status = QLabel()
        self.keys_status.setWordWrap(True)
        body.addWidget(self.keys_status)
        choose = QPushButton("Choose prod.keys...")
        choose.clicked.connect(self._pick_keys)
        body.addWidget(choose, alignment=Qt.AlignmentFlag.AlignLeft)
        note = QLabel("No Switch games? You don't need this.")
        note.setProperty("role", "third")
        body.addWidget(note)
        body.addSpacing(12)
        body.addWidget(QLabel("After this, drag your games into the window and press Start."))
        body.addStretch()
        self._refresh_keys()
        return page

    def _refresh_programs(self) -> None:
        self.tools.refresh()
        status = self.tools.status()
        total = len(status)
        outdated = self.tools.outdated()
        for key, mark in self._program_marks.items():
            mark.setText("Old version" if key in outdated
                         else "Installed" if status.get(key) else "Not installed")
        missing = sum(1 for ready in status.values() if not ready)
        stale = len(outdated)
        if not missing and not stale:
            self.programs_status.setText(f"All {total} programs are ready.")
            self.install_button.hide()
            return
        if missing and stale:
            text = (f"{missing + stale} of {total} programs need to be installed "
                    "or updated.")
        elif missing:
            text = f"{missing} of {total} programs still need to be installed."
        else:
            text = f"{stale} of {total} programs need an update."
        self.programs_status.setText(text)
        self.install_button.show()

    def _install(self) -> None:
        self._set_busy(True)
        self.install_button.setText("Installing...")
        self.install_log.show()
        self.install_log.appendPlainText("Starting.")
        self._worker = InstallWorker()
        self._worker.log.connect(self.install_log.appendPlainText)
        self._worker.done.connect(self._installed)
        self._worker.start()

    def _installed(self, errors: list[str]) -> None:
        for error in errors:
            self.install_log.appendPlainText(error)
        self.install_log.appendPlainText(
            "Some programs could not be installed. You can try again later from Tools."
            if errors else "Done.")
        self.install_button.setText("Install programs")
        self._set_busy(False)
        self._refresh_programs()

    def _set_busy(self, busy: bool) -> None:
        for button in (self.install_button, self.skip_button,
                       self.back_button, self.next_button):
            button.setEnabled(not busy)
        if not busy:
            self._update_next()

    def _installing(self) -> bool:
        return self._worker is not None and self._worker.isRunning()

    def selected_destination(self) -> Where:
        checked = self.destination_group.checkedButton()
        if checked is None:
            return Where.BESIDE
        return Where(checked.property("destination"))

    def choice(self) -> Choice:
        return Choice(self.selected_destination(), self.device_picker.target(),
                      str(self._roms) if self._roms is not None else "")

    def choose_destination(self, kind: Where, path: Path | None = None) -> None:
        """Select an option. For the ROMs folder, `path` can also be the card it's on."""
        self._stop_suggesting()
        if kind is Where.BESIDE:
            self.beside_radio.setChecked(True)
            return
        if kind is Where.DEVICE:
            self.device_radio.setChecked(True)
            self._update_next()
            return
        if path is not None:
            self._roms = resolve_roms_root(path)
        self.roms_radio.setChecked(True)
        self._refresh_paths()
        self._update_next()

    def _stop_suggesting(self) -> None:
        self._suggest_device = False

    def _device_changed(self) -> None:
        if self._suggest_device and self.device_picker.target() is not None:
            self._suggest_device = False
            self.device_radio.setChecked(True)
        self._update_next()

    def _pick(self) -> None:
        chosen = pick_folder(self, "Choose your ROMs folder")
        if chosen is None:
            return
        if chosen.path:
            self.choose_destination(Where.FOLDER, Path(chosen.path))
            return
        self.choose_destination(Where.DEVICE)
        self.device_picker.select_folder(chosen.names)

    def _refresh_paths(self) -> None:
        if self._roms is None:
            self.roms_path.setText("Nothing chosen yet")
            self.roms_path.setToolTip("")
            return
        self.roms_path.setText(self.roms_path.fontMetrics().elidedText(
            str(self._roms), Qt.TextElideMode.ElideMiddle, 360))
        self.roms_path.setToolTip(str(self._roms))

    def choose_keys(self, path: Path) -> None:
        self._keys = path
        self._refresh_keys()

    def _pick_keys(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose prod.keys", "", "Switch keys (*.keys);;All files (*)")
        if path:
            self.choose_keys(Path(path))

    def _current_keys(self) -> Path | None:
        if self._keys is not None:
            return self._keys
        if self.settings.keys_path and Path(self.settings.keys_path).is_file():
            return Path(self.settings.keys_path)
        return find_prod_keys()

    def _refresh_keys(self) -> None:
        found = self._current_keys()
        self.keys_status.setText(
            f"Found prod.keys in {found.parent}." if found else "No prod.keys found yet.")

    def _show(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        self.step_label.setText(f"Step {index + 1} of {self.pages.count()}")
        self.back_button.setVisible(index > 0)
        last = index == self.pages.count() - 1
        self.next_button.setText("Finish" if last else "Next")
        self._update_next()

    def _update_next(self) -> None:
        if self._installing():
            return
        on_destination = self.pages.currentIndex() == 1
        ready = self.choice().complete
        self.next_button.setEnabled(ready or not on_destination)
        self.destination_hint.setVisible(on_destination and not ready)

    def next_page(self) -> None:
        index = self.pages.currentIndex()
        if index == self.pages.count() - 1:
            self.finish()
            return
        self._show(index + 1)

    def back(self) -> None:
        self._show(max(0, self.pages.currentIndex() - 1))

    def finish(self) -> None:
        self.apply()
        state.save_welcome_done()
        self.accept()

    def apply(self) -> None:
        """Copy the choices into the settings."""
        choice = self.choice()
        if choice.complete:
            choice.apply_to(self.settings)
        if self._keys is not None:
            self.settings.keys_path = str(self._keys)

    def reject(self) -> None:
        if self._installing():
            return
        state.save_welcome_done()
        super().reject()

    def done(self, result: int) -> None:
        self.device_picker.close_down()
        super().done(result)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._installing():
            event.ignore()
            return
        super().closeEvent(event)
