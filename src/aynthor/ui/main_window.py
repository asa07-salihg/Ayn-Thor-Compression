"""The main window."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QDesktopServices,
    QDragEnterEvent,
    QDropEvent,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from aynthor import CHANGELOG_URL, ISSUES_URL, __version__
from aynthor.core.batch import Outcome, only_copies
from aynthor.core.device import com_thread, open_target
from aynthor.core.esde import audit_folders, resolve_roms_root, usable_pc_folder
from aynthor.core.estimate import Estimate, time_left
from aynthor.core.explain import Fix, explain_failure
from aynthor.core.formats import file_dialog_filter, format_info
from aynthor.core.groups import discover_folders, find_roms
from aynthor.core.intake import folder_label
from aynthor.core.jobs import build_jobs
from aynthor.core.models import CompressionFormat, ConversionJob, QueueItem
from aynthor.core.preflight import Problem, check_queue, missing_programs
from aynthor.core.presets import PRESETS
from aynthor.core.romlist import entries_to_queue, parse_list_file, summarize_list
from aynthor.core.settings import FormatSettings
from aynthor.core.switch import ContentType, content_warnings, summarize_group
from aynthor.core.system import find_prod_keys
from aynthor.core.text import counted, human_size
from aynthor.core.tools.manager import ToolsManager
from aynthor.core.tools.manifest import SPECS_BY_KEY
from aynthor.ui import icons, state, theme
from aynthor.ui.about_dialog import AboutDialog
from aynthor.ui.destination import DestinationDialog
from aynthor.ui.destination import describe as describe_destination
from aynthor.ui.failure_dialog import FailureDialog
from aynthor.ui.finish_dialog import FinishDialog
from aynthor.ui.job_runner import JobRunner
from aynthor.ui.preflight_dialog import PreflightDialog
from aynthor.ui.queue_cells import (
    STATUS_DONE,
    STATUS_FAILED,
    STATUS_SENDING,
    STATUS_SKIPPED,
    STATUS_WORKING,
)
from aynthor.ui.queue_view import QueueTable
from aynthor.ui.run_panel import RunPanel
from aynthor.ui.settings_dialog import SettingsDialog
from aynthor.ui.theme import Mode
from aynthor.ui.tools_dialog import ToolsDialog
from aynthor.ui.update_check import UpdateCheck
from aynthor.ui.welcome_dialog import WelcomeDialog

# Formats in a list that mean the file stays as it is.
_NOT_CONVERTED = {"-", "Z64"}
_TITLE = f"Ayn Thor Compression {__version__}"

_STATUS_FOR = {
    Outcome.DONE.value: STATUS_DONE,
    Outcome.FAILED.value: STATUS_FAILED,
    Outcome.SKIPPED.value: STATUS_SKIPPED,
}


def _existing_folder(path: Path) -> Path | None:
    """The nearest folder that exists."""
    for candidate in (path, *path.parents):
        if candidate.is_dir():
            return candidate
    return None


@dataclass
class _Run:
    """Counts for the current or last run."""

    total: int = 0
    done: int = 0
    ok: int = 0
    failed: int = 0
    skipped: int = 0
    saved: int = 0          # bytes
    cancelled: bool = False
    last_output: Path | None = None
    sending: set[int] = field(default_factory=set)      # row ids
    names: dict[int, str] = field(default_factory=dict)
    estimate: Estimate = field(default_factory=lambda: Estimate(time.monotonic()))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(_TITLE)
        self.setWindowIcon(theme.app_icon())
        self.resize(1000, 640)
        self.setMinimumSize(800, 500)

        self.settings = FormatSettings()
        self.tools = ToolsManager()
        self._runner: JobRunner | None = None
        self._run = _Run()
        self._icon_buttons: dict[QPushButton, str] = {}
        self._update_check = UpdateCheck(self)

        self._build()
        self._restore_session()

    def _build(self) -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._build_toolbar())
        layout.addWidget(self._build_queue(), stretch=1)
        self.run_panel = RunPanel()
        self.run_panel.hide()
        layout.addWidget(self.run_panel)
        layout.addWidget(self._build_log())
        layout.addWidget(self._build_bottom_bar())

        self._clock = QTimer(self)
        self._clock.setInterval(1000)
        self._clock.timeout.connect(self._update_progress)
        # For drops next to the queue.
        self.setAcceptDrops(True)
        self.setCentralWidget(root)
        self._install_shortcuts()

    def _build_toolbar(self) -> QWidget:
        bar = QFrame()
        bar.setProperty("role", "toolbar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(6, 5, 6, 5)
        row.setSpacing(2)
        for text, icon_name, tip, slot in (
            ("Add files", "add-file", "Ctrl+O", self._pick_files),
            ("Add folder", "add-folder", "Add a folder and every game in it (Ctrl+Shift+O)",
             self._pick_folder),
            ("Import list", "list", "Find the games of a text list in your ROMs folder (Ctrl+I)",
             self._import_list),
        ):
            row.addWidget(self._tool(text, icon_name, tip, slot))
        row.addStretch()
        self.settings_button = self._tool(
            "Settings", "settings", "Ctrl+,", lambda: self._show_settings())
        row.addWidget(self.settings_button)
        self.tools_button = self._tool(
            "Tools", "tools", "The programs that do the converting (Ctrl+T)", self._show_tools)
        row.addWidget(self.tools_button)
        self.more_button = self._tool("", "more", "More", None)
        self.more_button.setMenu(self._build_more_menu())
        row.addWidget(self.more_button)
        return bar

    def _tool(self, text: str, icon_name: str, tip: str,
              slot: Callable[[], None] | None) -> QPushButton:
        button = QPushButton(text)
        button.setProperty("subtle", True)
        button.setToolTip(tip)
        button.setAccessibleName(text or tip)
        self._icon_buttons[button] = icon_name
        icons.set_button_icon(button, icon_name)
        if slot is not None:
            button.clicked.connect(lambda _checked=False: slot())
        return button

    def _build_more_menu(self) -> QMenu:
        menu = QMenu(self)

        self.guide_action = QAction("Setup guide...", self)
        self.guide_action.setToolTip(
            "Install the programs, choose where games go, find Switch keys.")
        self.guide_action.triggered.connect(self.show_welcome)
        menu.addAction(self.guide_action)
        menu.addSeparator()

        for text, slot in (("Expand all", lambda: self.queue.expandAll()),
                           ("Collapse all", lambda: self.queue.collapseAll())):
            action = QAction(text, self)
            action.triggered.connect(slot)
            menu.addAction(action)
        menu.addSeparator()

        appearance = menu.addMenu("Appearance")
        group = QActionGroup(self)
        group.setExclusive(True)
        self.theme_actions: dict[Mode, QAction] = {}
        for label, mode in (("Match Windows", Mode.SYSTEM),
                            ("Light", Mode.LIGHT),
                            ("Dark", Mode.DARK)):
            action = QAction(label, self, checkable=True)
            action.triggered.connect(lambda _c, m=mode: self._set_theme(m))
            group.addAction(action)
            appearance.addAction(action)
            self.theme_actions[mode] = action

        menu.addSeparator()
        open_tools = QAction("Open tools folder", self)
        open_tools.triggered.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.tools.tools_root))))
        menu.addAction(open_tools)

        changelog = QAction(f"What's new in {__version__}", self)
        changelog.triggered.connect(
            lambda: QDesktopServices.openUrl(QUrl(CHANGELOG_URL)))
        menu.addAction(changelog)

        self.update_action = QAction("Check for updates", self)
        self.update_action.setToolTip(
            "Ask GitHub whether a newer release exists. Nothing is downloaded "
            "or installed without asking.")
        self.update_action.triggered.connect(self._update_check.run)
        menu.addAction(self.update_action)

        report = QAction("Report a problem", self)
        report.setToolTip("Open the project's issue page. Copy the log into your report.")
        report.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(ISSUES_URL)))
        menu.addAction(report)

        about = QAction("About", self)
        about.triggered.connect(lambda: AboutDialog(self).exec())
        menu.addAction(about)
        return menu

    def _build_queue(self) -> QWidget:
        self.queue = QueueTable()
        self.queue.queue_changed.connect(self._on_queue_changed)
        self.queue.settings_requested.connect(self._show_settings)
        self.queue.failure_clicked.connect(self._explain_failure)
        self.queue.paths_dropped.connect(self._dropped_on_queue)
        return self.queue

    def _build_log(self) -> QWidget:
        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("log")
        self.log_view.setReadOnly(True)
        self.log_view.setFixedHeight(150)
        self.log_view.setMaximumBlockCount(5000)  # a full SD card is a long log
        self.log_view.hide()
        return self.log_view

    def _build_bottom_bar(self) -> QWidget:
        bar = QFrame()
        bar.setProperty("role", "bar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(14, 9, 14, 9)
        row.setSpacing(10)

        self.summary_label = QLabel()
        self.summary_label.setProperty("role", "second")
        row.addWidget(self.summary_label)

        self.skipped_button = QPushButton()
        self.skipped_button.setProperty("subtle", True)
        self.skipped_button.setToolTip("Some files were not added. Click to see why.")
        self.skipped_button.clicked.connect(self._open_log)
        self.skipped_button.hide()
        row.addWidget(self.skipped_button)

        self.destination_button = QPushButton()
        self.destination_button.setToolTip("Where finished games go. Click to change it.")
        self.destination_button.clicked.connect(lambda: self._choose_destination())
        row.addWidget(self.destination_button)

        row.addStretch()

        self.log_button = QPushButton("Log")
        self.log_button.setProperty("subtle", True)
        self.log_button.setCheckable(True)
        self.log_button.setToolTip("Show what the converters are printing (Ctrl+L)")
        self.log_button.toggled.connect(self._toggle_log)
        row.addWidget(self.log_button)

        self.clear_button = QPushButton("Clear queue")
        self.clear_button.setProperty("subtle", True)
        self.clear_button.clicked.connect(self.queue.clear_queue)
        self.clear_button.clicked.connect(self.skipped_button.hide)
        row.addWidget(self.clear_button)

        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self._cancel)
        self.cancel_button.hide()
        row.addWidget(self.cancel_button)

        self.start_button = QPushButton("Start")
        self.start_button.setProperty("accent", True)
        self.start_button.setEnabled(False)
        self.start_button.clicked.connect(self._start)
        row.addWidget(self.start_button)
        return bar

    def _install_shortcuts(self) -> None:
        for keys, slot in (
            ("Ctrl+O", self._pick_files),
            ("Ctrl+Shift+O", self._pick_folder),
            ("Ctrl+I", self._import_list),
            ("Ctrl+,", self.settings_button.click),
            ("Ctrl+T", self.tools_button.click),
            ("Ctrl+Return", self._start),
        ):
            action = QAction(self)
            action.setShortcut(QKeySequence(keys))
            action.triggered.connect(slot)
            self.addAction(action)

        toggle_log = QAction(self)
        toggle_log.setShortcut(QKeySequence("Ctrl+L"))
        toggle_log.triggered.connect(self.log_button.toggle)
        self.addAction(toggle_log)

        remove = QAction(self)
        remove.setShortcut(QKeySequence.StandardKey.Delete)
        remove.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        remove.triggered.connect(self.queue.remove_selected)
        self.queue.addAction(remove)

    def _restore_session(self) -> None:
        state.load_into(self.settings)
        state.load_presets_into(PRESETS)

        keys = Path(self.settings.keys_path) if self.settings.keys_path else find_prod_keys()
        if keys and keys.is_file():
            self.settings.keys_path = str(keys)
            # Only the folder name, because people paste the log into bug reports.
            self._log(f"Switch keys: found in {keys.parent.name or keys.parent}")

        self.theme_actions[state.load_mode()].setChecked(True)

        geometry = state.restore_geometry()
        if geometry:
            self.restoreGeometry(geometry)

        self.queue.apply_settings(self.settings)
        self._refresh_summary()
        self._refresh_tool_warning()

    def maybe_show_welcome(self) -> None:
        """Show the setup guide the first time."""
        if not state.welcome_done():
            QTimer.singleShot(0, self.show_welcome)

    def show_welcome(self) -> None:
        WelcomeDialog(self.settings, self.tools, self).exec()
        state.save(self.settings, self.saveGeometry())
        self.tools.refresh()
        self.queue.apply_settings(self.settings)
        self._refresh_summary()
        self._refresh_tool_warning()

    def closeEvent(self, event) -> None:
        if self._runner is not None and self._runner.isRunning():
            answer = QMessageBox.question(
                self, "Still converting",
                "A conversion is still running. Stop it and close?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._runner.cancel()
            self._runner.wait(5000)

        self._update_check.close()
        state.save(self.settings, self.saveGeometry())
        state.save_presets(PRESETS)
        super().closeEvent(event)

    def _on_queue_changed(self) -> None:
        self._refresh_summary()
        self._refresh_tool_warning()

    def _refresh_summary(self) -> None:
        count = self.queue.rowCount()
        running = self._runner is not None and self._runner.isRunning()
        populated = self.queue.topLevelItemCount() > 0

        parts: list[str] = []
        if count:
            parts.append(counted(count, "file"))
            parts.append(human_size(self.queue.total_input_bytes()))
        if self._run.saved > 0 and not running:
            parts.append(f"{human_size(self._run.saved)} saved")
        self.summary_label.setText(", ".join(parts))
        self.summary_label.setVisible(bool(parts))

        self.start_button.setEnabled(count > 0 and not running)
        self.clear_button.setEnabled(populated and not running)
        self._refresh_destination()

    def _refresh_destination(self) -> None:
        """Show where games will go."""
        text = describe_destination(self.settings)
        metrics = self.destination_button.fontMetrics()
        self.destination_button.setText(
            metrics.elidedText(text, Qt.TextElideMode.ElideMiddle, 380))
        self.destination_button.setToolTip(f"{text}\nClick to change where games go.")

    def _refresh_tool_warning(self) -> None:
        """Show which tools are missing for the games in the queue."""
        missing = missing_programs(self.queue.queue_items(), self.tools.is_available)
        if not missing:
            self.start_button.setToolTip("Convert everything in the queue (Ctrl+Enter)")
            return
        names = ", ".join(sorted(
            SPECS_BY_KEY[key].label if key in SPECS_BY_KEY else key for key in missing))
        self.start_button.setToolTip(
            f"Not installed yet: {names}. Press Start and the app offers to install them.")

    def _pick_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Add files", "", file_dialog_filter())
        if paths:
            self._add([Path(p) for p in paths])

    def _pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Add a folder")
        if folder:
            self._add([Path(folder)])

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if QueueTable.dropped_paths(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def dropEvent(self, event: QDropEvent) -> None:
        paths = [p for p in QueueTable.dropped_paths(event) if p.exists()]
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        if paths:
            self._add(paths)

    def _dropped_on_queue(self, paths: list[Path], folder) -> None:
        before = self.queue.last_id()
        self._add(paths)
        if folder is not None and all(p.is_file() for p in paths):
            joined = self.queue.adopt(folder, before)
            if joined:
                self._log(f"Added {counted(joined, 'file')} to "
                          f"{folder.text(QueueTable.COL_FILE)}.")

    def _add(self, paths: list[Path]) -> None:
        files: list[Path] = []
        labels: dict[Path, str] = {}
        folders = 0
        for path in paths:
            if path.is_dir():
                folders += self.queue.add_folder_tree(path, discover_folders(path), self.settings)
                for rom in find_roms(path):
                    files.append(rom)
                    labels[rom] = folder_label(path, rom)
            elif path.is_file():
                files.append(path)

        added, skipped = self.queue.add_paths(files, self.settings, labels)
        folders -= self.queue.apply_empty_folder_setting()
        self.skipped_button.setText(f"{len(skipped)} skipped")
        self.skipped_button.setVisible(bool(skipped))

        if folders > 0:
            self._log(f"Added {counted(folders, 'folder')}.")
        if added:
            self._log(f"Added {counted(added, 'file')}.")
        for reason in skipped:
            self._log(f"Skipped {reason}")
        if not added and not skipped:
            if files:
                self._log("Nothing added. Those files are already in the queue.")
            elif folders <= 0:
                self._log("No ROMs found.")
        self._refresh_summary()

    def _import_list(self) -> None:
        """Import a text list and queue the games it finds."""
        list_path, _ = QFileDialog.getOpenFileName(
            self, "Choose a list file", "", "Text and Markdown (*.txt *.md);;All files (*)")
        if not list_path:
            return
        roms_root = QFileDialog.getExistingDirectory(self, "Where are the ROMs?")
        if not roms_root:
            return

        entries = parse_list_file(Path(list_path))
        if not entries:
            QMessageBox.warning(
                self, "Nothing to import",
                "No entries were found in that file.\n\n"
                "A line should read either\n"
                "    Chrono Cross -> psx -> CHD\n"
                "or\n"
                "    | Chrono Cross | psx | CHD |")
            return

        self.log_button.setChecked(True)
        root = resolve_roms_root(Path(roms_root))
        self._log(f"ROMs root: {root}")

        compressible = self._report_list_contents(entries, root)
        matched = entries_to_queue(entries, root)

        added = self.queue.add_from_list(
            [(m.path, m.format, m.options) for m in matched], self.settings)
        self._log(f"Found and added {counted(added, 'file')}.")

        self._report_switch_sets(matched)
        if added < compressible:
            self._log("Some entries had no match. Check the folder names and file names.")
        self._refresh_summary()

    def _report_list_contents(self, entries: list, root: Path) -> int:
        """Log the folders that were found. Returns how many games should end up in the queue."""
        wanted = {e.platform for e in entries if e.target_format not in _NOT_CONVERTED}
        audit = audit_folders(root, wanted)
        if audit.found:
            found = ", ".join(f"{p} ({', '.join(v)})" for p, v in sorted(audit.found.items()))
            self._log(f"Found folders: {found}")
        if audit.missing:
            self._log("No folder for: " + ", ".join(sorted(audit.missing)))

        summary = summarize_list(entries)
        skipped = sum(count for fmt, count in summary.items() if fmt in _NOT_CONVERTED)
        compressible = len(entries) - skipped
        self._log(f"List has {len(entries)} entries, {compressible} of them compressible.")
        return compressible

    def _report_switch_sets(self, matched: list) -> None:
        """Warn about updates and DLC without their base game."""
        sets: dict[str, list[ContentType]] = {}
        for entry in matched:
            if entry.platform != "switch":
                continue
            game = entry.options.get("game_group", entry.path.stem)
            sets.setdefault(game, []).append(
                ContentType(entry.options.get("content_type", ContentType.BASE.value)))

        for game, parts in sorted(sets.items()):
            if len(parts) > 1:
                self._log(f"  {game}: {summarize_group(parts)}")
            for warning in content_warnings(parts):
                self._log(f"  Warning, {game}: {warning}")

    def _start(self) -> None:
        if self.queue.rowCount() == 0 or not self.start_button.isEnabled():
            return

        queue = [
            (row, item) for row, item in self.queue.queue_items()
            if self.queue.row_status(row) != STATUS_DONE
        ]
        skipped = self._preflight(queue)
        if skipped is None:
            return
        for row in skipped:
            self.queue.update_status(row, STATUS_SKIPPED, "Left out of this run.")

        jobs = build_jobs([(row, item) for row, item in queue if row not in skipped],
                          self.settings)
        if not jobs:
            self._open_log()
            self._log("Nothing left to run: every file was skipped." if skipped
                      else "Nothing to run.")
            return

        self._run = _Run(total=len(jobs), skipped=len(skipped))
        for row, job in jobs:
            name = job.member.rsplit("/", 1)[-1] or job.input_path.name
            self._run.names[row] = name
            self._run.estimate.add(row, job.input_size, converts=not only_copies(job),
                                   sends=bool(job.remote))
        self.run_panel.show_progress(0)
        self._runner = JobRunner(jobs, policy=self.settings.on_conflict,
                                 device=self.settings.device)
        self._runner.log.connect(self._log)
        self._runner.job_started.connect(self._on_job_started)
        self._runner.job_progress.connect(self._on_job_progress)
        self._runner.job_stage.connect(self._on_job_stage)
        self._runner.job_finished.connect(self._on_job_finished)
        self._runner.finished.connect(self._on_all_finished)
        self._show_running(True)
        self._runner.start()
        self._refresh_summary()

    def _show_running(self, running: bool) -> None:
        self.queue.set_locked(running)
        self.run_panel.setVisible(running)
        if running:
            self._clock.start()
        else:
            self._clock.stop()
            self.setWindowTitle(_TITLE)
        self.cancel_button.setVisible(running)
        self.cancel_button.setEnabled(True)
        self.cancel_button.setText("Cancel")
        self.start_button.setVisible(not running)
        # These change where the waiting games go, replace a program that's in use, or restart
        # the app.
        for control in (self.settings_button, self.destination_button, self.tools_button,
                        self.guide_action, self.update_action):
            control.setEnabled(not running)

    def _preflight(self, queue: list[tuple[int, QueueItem]]) -> set[int] | None:
        """Ask about problems before starting. Returns the rows to leave out, or None to
        cancel.
        """
        problems = check_queue(queue, self.settings, is_available=self.tools.is_available,
                               device_ready=self._device_ready)
        if not problems and not self.settings.delete_source:
            return set()
        dialog = PreflightDialog(problems, self.settings, self._recheck,
                                 use_keys=self._use_keys,
                                 deletes_sources=self.settings.delete_source, parent=self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        self.tools.refresh()
        self._refresh_tool_warning()
        return dialog.skipped_rows() if accepted else None

    def _recheck(self) -> list[Problem]:
        self.tools.refresh()
        return check_queue(self.queue.queue_items(), self.settings,
                           is_available=self.tools.is_available,
                           device_ready=self._device_ready)

    def _device_ready(self) -> str:
        """An empty string if the device can be opened, or the reason it can't."""
        target = self.settings.device
        if target is None:
            return ""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            with com_thread() as runtime, open_target(target, runtime):
                return ""
        except OSError as exc:
            return str(exc)
        finally:
            QApplication.restoreOverrideCursor()

    def _use_keys(self, path: Path) -> None:
        """Use these keys for all Switch rows, including those with their own path."""
        self.settings.keys_path = str(path)
        self.settings.options.setdefault(CompressionFormat.NSZ, {})["keys_path"] = str(path)
        self.queue.apply_format_options(CompressionFormat.NSZ, {"keys_path": str(path)})
        self._log(f"Switch keys: using the file in {path.parent.name or path.parent}")

    def _cancel(self) -> None:
        if self._runner is not None and self._runner.isRunning():
            self._run.cancelled = True
            self._runner.cancel()
            self.cancel_button.setEnabled(False)
            self.cancel_button.setText("Stopping")

    def _on_job_started(self, row: int) -> None:
        node = self.queue.file_at(row)
        becomes = node.text(self.queue.COL_BECOMES) if node is not None else ""
        self._show_step(row, becomes)
        self.queue.update_status(row, STATUS_WORKING)
        if node is not None:
            self.queue.scrollToItem(node)

    def _show_step(self, row: int, step: str) -> None:
        run = self._run
        step = f", {step}" if step else ""
        self.run_panel.show_game(
            f"{run.done + 1} of {run.total}: {run.names.get(row, '')}{step}")

    def _on_job_progress(self, row: int, percent: int) -> None:
        sending = row in self._run.sending
        self._run.estimate.update(row, percent, sending=sending)
        self.queue.update_status(row, f"{STATUS_SENDING} {percent}%" if sending else f"{percent}%")
        self._update_progress()

    def _on_job_stage(self, row: int, stage: str) -> None:
        self._run.sending.add(row)
        self._show_step(row, stage[:1].lower() + stage[1:])
        self._log(f"  {stage}...")

    def _on_job_finished(self, row: int, job: ConversionJob, outcome: str, message: str) -> None:
        run = self._run
        run.done += 1
        if outcome == Outcome.SKIPPED.value:
            run.estimate.skip(row)
        else:
            run.estimate.finish(row)
        self.queue.update_status(row, _STATUS_FOR[outcome], message)
        self._log(f"{_STATUS_FOR[outcome]}: {job.input_path.name}. {message}")
        if outcome == Outcome.SKIPPED.value:
            run.skipped += 1
        elif outcome == Outcome.FAILED.value:
            run.failed += 1
            self._open_log()
        else:
            run.ok += 1
            run.last_output = job.output_path
            self.queue.record_result(row, job.input_size, job.output_size)
            if job.output_size:
                run.saved += job.input_size - job.output_size
        self._update_progress()
        self._refresh_summary()

    def _update_progress(self) -> None:
        run = self._run
        done = min(1.0, run.estimate.fraction) if run.done < run.total else 1.0
        seconds = run.estimate.seconds_left(time.monotonic())
        self.run_panel.show_progress(
            done, time_left(seconds) if seconds is not None and done < 1 else "",
            f"{human_size(run.saved)} saved" if run.saved > 0 else "")
        if self._runner is not None and self._runner.isRunning():
            self.setWindowTitle(f"{int(done * 100)}% - {_TITLE}")

    def _on_all_finished(self) -> None:
        self._show_running(False)
        self._refresh_summary()
        saved = self._run.saved
        self._log(f"Finished. Saved {human_size(saved)}." if saved > 0 else "Finished.")
        if not self._run.cancelled:
            QApplication.alert(self)
            self._show_finish()

    def _show_finish(self) -> None:
        dialog = FinishDialog(
            self._run.ok, self._run.failed, self._run.skipped, max(0, self._run.saved),
            self._results_folder(), self)
        dialog.finished.connect(lambda _code: self._after_finish(dialog))
        dialog.open()

    def _after_finish(self, dialog: FinishDialog) -> None:
        if dialog.choice == FinishDialog.OPEN_FOLDER:
            self._open_folder(self._results_folder())
        elif dialog.choice == FinishDialog.SHOW_FAILURES:
            failed = self.queue.failed_ids()
            node = self.queue.file_at(failed[0]) if failed else None
            if node is not None:
                self.queue.scrollToItem(node)
                self.queue.setCurrentItem(node)
                self._explain_failure(failed[0])

    def _results_folder(self) -> Path | None:
        """The folder with this run's results. None for a device."""
        if self.settings.device is not None:
            return None
        folder = usable_pc_folder(self.settings.esde_root)
        if folder:
            return resolve_roms_root(Path(folder))
        if self.settings.output_dir:
            return Path(self.settings.output_dir)
        if self._run.last_output is not None:
            return _existing_folder(self._run.last_output.parent)
        return None

    @staticmethod
    def _open_folder(folder: Path | None) -> None:
        if folder is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _explain_failure(self, item_id: int) -> None:
        message = self.queue.failure_message(item_id)
        if message is None:
            return
        node = self.queue.file_at(item_id)
        name = node.text(self.queue.COL_FILE) if node is not None else ""
        dialog = FailureDialog(name, explain_failure(message), self)
        dialog.exec()
        self._apply_fix(dialog.chosen_fix, item_id)

    def _apply_fix(self, fix: Fix | None, item_id: int) -> None:
        if fix is Fix.OPEN_TOOLS:
            self._show_tools()
        elif fix is Fix.CHOOSE_KEYS:
            path, _ = QFileDialog.getOpenFileName(
                self, "Choose prod.keys", "", "Switch keys (*.keys);;All files (*)")
            if path:
                self._use_keys(Path(path))
        elif fix is Fix.OPEN_FOLDER:
            output = self.queue.output_of(item_id)
            self._open_folder(
                _existing_folder(output.parent) if output else self._results_folder())
        elif fix is Fix.GET_7ZIP:
            QDesktopServices.openUrl(QUrl("https://www.7-zip.org/"))

    def _show_settings(self, fmt: CompressionFormat | None = None) -> None:
        dialog = SettingsDialog(self.settings, PRESETS, self)
        if fmt is not None:
            dialog.show_format(fmt)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        self.settings = dialog.result_settings()
        if dialog.presets_touched:
            self._log("Platform presets updated. Files added from now on will use them.")
        self.queue.apply_settings(self.settings)
        # Only pages that were edited, or the settings a PS2 row got from its preset would
        # be lost.
        for changed in dialog.changed_formats():
            rows = self.queue.apply_format_options(changed, self.settings.for_format(changed))
            if rows:
                self._log(f"The new {format_info(changed).label} settings are used for "
                          f"{counted(rows, 'game')} in the queue.")
        self._refresh_summary()

    def _choose_destination(self) -> None:
        dialog = DestinationDialog(self.settings, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.queue.apply_settings(self.settings)
        self._log(describe_destination(self.settings) + ".")
        self._refresh_summary()

    def _show_tools(self) -> None:
        ToolsDialog(self).exec()
        self.tools.refresh()
        self._refresh_summary()
        self._refresh_tool_warning()

    def _open_log(self) -> None:
        self.log_button.setChecked(True)

    def _toggle_log(self, visible: bool) -> None:
        self.log_view.setVisible(visible)

    def _set_theme(self, mode: Mode) -> None:
        app = QApplication.instance()
        if app is None:
            return
        theme.apply_theme(app, mode)
        self.queue.refresh_colours()
        self._apply_icons()
        state.save_mode(mode)

    def _apply_icons(self) -> None:
        for button, name in self._icon_buttons.items():
            icons.set_button_icon(button, name)

    def _log(self, text: str) -> None:
        self.log_view.appendPlainText(text)
