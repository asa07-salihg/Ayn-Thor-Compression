"""The queue: a tree of consoles, game folders and files.

Rows are tree items. Their data is stored under the roles in `queue_cells`, and `read` and
`_write` convert it to and from a `QueueItem`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, ClassVar

from PySide6.QtCore import QModelIndex, QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QFont, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHeaderView,
    QInputDialog,
    QMessageBox,
    QTreeWidget,
)
from PySide6.QtWidgets import QTreeWidgetItem as Node

from aynthor.core.esde import ESDE_PLATFORM_FOLDERS, FOLDER_TO_PLATFORM
from aynthor.core.explain import explain_failure
from aynthor.core.formats import FORMAT_CATALOG, FormatInfo, can_reverse, format_info
from aynthor.core.groups import (
    assign_to_folder,
    best_disk_game_folder,
    folder_kind,
    folder_platform,
    group_folder_name,
    on_disk_members,
    rename_game_folder,
    unassign,
)
from aynthor.core.intake import queue_items_for, row_mode, with_switch_metadata
from aynthor.core.models import CompressionFormat, ConversionMode, QueueItem
from aynthor.core.output import (
    disc_part,
    forget_roms_root,
    is_game_folder,
    output_for,
    platform_destination,
    safe_folder_name,
    strip_disc_tag,
)
from aynthor.core.presets import PRESETS, detect_platform_format, platform_label
from aynthor.core.settings import FormatSettings
from aynthor.core.sheets import disc_size
from aynthor.core.switch import ContentType, canonical_title, is_switch_rom, titles_share_game
from aynthor.core.text import counted, human_size
from aynthor.ui import queue_menu, tabs, theme
from aynthor.ui.queue_cells import (
    BECOMES_NOTHING,
    KIND_FILE,
    KIND_FOLDER,
    ROLE_DISK_ANCHOR,
    ROLE_FAILURE,
    ROLE_FOLDER_KEY,
    ROLE_FOLDER_KIND,
    ROLE_FORMAT,
    ROLE_ID,
    ROLE_KIND,
    ROLE_LABEL,
    ROLE_MEMBER,
    ROLE_MODE,
    ROLE_OPTIONS,
    ROLE_PATH,
    ROLE_PICKED,
    ROLE_PLATFORM,
    ROLE_SORT,
    STATUS_COLOURS,
    STATUS_FAILED,
    STATUS_ON_CARD,
    STATUS_READY,
    FileCell,
    MenuCell,
    SavedCell,
    StatusCell,
)

_NO_PLATFORM = "Choose..."
_EMPTY_QUEUE = "Drag games here. A whole SD card is fine too."
_SHELF_STEP, _SHELF_HEIGHT = 52, 30
_EMPTY_FOLDER = "Empty, drop files here"

# These can write more than one kind of file, so the file's extension is shown instead.
_SHOW_EXTENSION = frozenset({
    CompressionFormat.Z3DS, CompressionFormat.CSO, CompressionFormat.SEVEN_ZIP})

# Options that belong to the file and stay when its format or console changes.
_FILE_OPTIONS = ("game_group", "content_type", "game_folder", "disk_anchor", "on_disk",
                 "title_family", "keep_name")


def _resolved(path: Path) -> str:
    try:
        return str(path.resolve())
    except OSError:
        return str(path)


def _first_word(title: str) -> str:
    return title.casefold().split(" ", 1)[0]


class QueueTable(QTreeWidget):
    queue_changed = Signal()
    settings_requested = Signal(object)        # CompressionFormat
    failure_clicked = Signal(int)              # row id
    paths_dropped = Signal(list, object)       # paths, the game folder they landed on or None

    (COL_FILE, COL_GAME, COL_TYPE, COL_PLATFORM,
     COL_BECOMES, COL_SIZE, COL_SAVED, COL_STATUS) = range(8)
    _HEADERS = ("File", "Game", "Part", "Platform", "Becomes", "Size", "Saved", "Status")
    _HAS_MENU = (COL_TYPE, COL_PLATFORM, COL_BECOMES)
    _HEADER_TIPS: ClassVar[dict[int, str]] = {
        COL_TYPE: "Base game, update or DLC for Switch, or the disc. Click to change it.",
        COL_PLATFORM: "The console this game is for. Click to change it.",
        COL_BECOMES: "What the file is turned into. Click to change it.",
        COL_SAVED: "How much smaller the file got. The orange part is what's left of it.",
        COL_STATUS: "Click Failed to see what went wrong.",
    }

    def __init__(self) -> None:
        super().__init__()
        self.setHeaderLabels(self._HEADERS)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setUniformRowHeights(True)
        self.setIndentation(22)
        self.setAnimated(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setMouseTracking(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_menu)
        self.itemClicked.connect(self._on_item_clicked)
        for column in self._HAS_MENU:
            self.setItemDelegateForColumn(
                column, MenuCell(self))
        self.setItemDelegateForColumn(self.COL_FILE, FileCell(self))
        self.setItemDelegateForColumn(self.COL_SAVED, SavedCell(self))
        self.setItemDelegateForColumn(self.COL_STATUS, StatusCell(self))
        self._build_header()

        # In pixels, because the stylesheet uses them too and the point size would be -1.
        self._mono = QFont(theme.MONO.split(",")[0].strip('"'))
        self._mono.setPixelSize(13)

        self._settings = FormatSettings()
        self._locked = False
        self._bulk_change = False
        self._drop_hover: Node | None = None
        self._next_id = 1
        self._total_bytes = 0
        self._queued: set[tuple[Path, str]] = set()
        self._by_id: dict[int, Node] = {}
        self._folders_by_key: dict[str, Node] = {}
        self._folders_by_name: dict[str, Node] = {}
        self._games_by_family: dict[str, Node] = {}
        self._games_by_word: dict[str, list[Node]] = {}
        self._card_games: dict[Path, list[Path]] = {}
        self._join_answers: dict[str, bool] = {}

    def _build_header(self) -> None:
        header = self.header()
        header.setStretchLastSection(False)
        header.setHighlightSections(False)
        header.setMinimumSectionSize(60)
        header.setSectionResizeMode(self.COL_FILE, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(self.COL_TYPE, QHeaderView.ResizeMode.ResizeToContents)
        for column, width in ((self.COL_PLATFORM, 176), (self.COL_BECOMES, 124),
                              (self.COL_SIZE, 84), (self.COL_SAVED, 116),
                              (self.COL_STATUS, 124)):
            self.setColumnWidth(column, width)
        for column in range(self.columnCount()):
            side = (Qt.AlignmentFlag.AlignRight if column in (self.COL_SIZE, self.COL_SAVED)
                    else Qt.AlignmentFlag.AlignLeft)
            self.headerItem().setTextAlignment(column, side | Qt.AlignmentFlag.AlignVCenter)
            self.headerItem().setToolTip(column, self._HEADER_TIPS.get(column, ""))
        self.setColumnHidden(self.COL_GAME, True)
        self.setColumnHidden(self.COL_TYPE, True)

    # Reading the tree

    def _children(self, parent: Node | None) -> list[Node]:
        if parent is None:
            return [self.topLevelItem(i) for i in range(self.topLevelItemCount())]
        return [parent.child(i) for i in range(parent.childCount())]

    def _walk(self, below: Node | None = None) -> Iterator[Node]:
        """Every row under `below`, from top to bottom."""
        for node in self._children(below):
            yield node
            if node.childCount():
                yield from self._walk(node)

    def files(self) -> list[Node]:
        return [node for node in self._walk() if self.is_file(node)]

    def folders(self) -> list[Node]:
        return [node for node in self._walk() if self.is_folder(node)]

    def _files_in(self, folder: Node) -> list[Node]:
        return [node for node in self._children(folder) if self.is_file(node)]

    def is_file(self, node: Node | None) -> bool:
        return node is not None and node.data(self.COL_FILE, ROLE_KIND) == KIND_FILE

    def is_folder(self, node: Node | None) -> bool:
        return node is not None and node.data(self.COL_FILE, ROLE_KIND) == KIND_FOLDER

    def is_game(self, node: Node | None) -> bool:
        """True for a game folder, as opposed to a console folder."""
        return node is not None and node.data(self.COL_FILE, ROLE_FOLDER_KIND) == "game"

    def is_failed(self, node: Node | None) -> bool:
        return (node is not None and self.is_file(node)
                and node.text(self.COL_STATUS) == STATUS_FAILED)

    def _options(self, node: Node) -> dict[str, Any]:
        return dict(node.data(self.COL_FILE, ROLE_OPTIONS) or {})

    def _on_card(self, node: Node) -> bool:
        """True for a file that is only shown because it's already in the game's folder."""
        return bool(self._options(node).get("on_disk"))

    def _folder_platform(self, folder: Node) -> str:
        return folder.data(self.COL_FILE, ROLE_PLATFORM) or ""

    def rowCount(self) -> int:
        """Number of files that will run."""
        return sum(not self._on_card(node) for node in self.files())

    def total_input_bytes(self) -> int:
        return self._total_bytes

    def queue_items(self) -> list[tuple[int, QueueItem]]:
        return [(node.data(self.COL_FILE, ROLE_ID), self.read(node)) for node in self.files()]

    def file_at(self, row_id: int) -> Node | None:
        return self._by_id.get(row_id)

    def row_status(self, row_id: int) -> str:
        node = self._by_id.get(row_id)
        return node.text(self.COL_STATUS) if node is not None else ""

    def output_of(self, row_id: int) -> Path | None:
        node = self._by_id.get(row_id)
        return node.data(self.COL_BECOMES, ROLE_PATH) if node is not None else None

    def failure_message(self, row_id: int) -> str | None:
        """The converter's error, or None if the row didn't fail."""
        node = self._by_id.get(row_id)
        if node is None or not self.is_failed(node):
            return None
        return node.data(self.COL_STATUS, ROLE_FAILURE) or ""

    def failed_ids(self) -> list[int]:
        return [node.data(self.COL_FILE, ROLE_ID) for node in self.files()
                if self.is_failed(node)]

    def accepted_formats(self, node: Node) -> list[FormatInfo]:
        item = self.read(node)
        extension = Path(item.source_name).suffix.lower()
        return [info for info in FORMAT_CATALOG if extension in info.extensions]

    def read(self, node: Node) -> QueueItem:
        size = node.data(self.COL_SIZE, ROLE_SORT)
        fmt = node.data(self.COL_BECOMES, ROLE_FORMAT)
        return QueueItem(
            path=node.data(self.COL_FILE, ROLE_PATH),
            format=CompressionFormat(fmt) if fmt else None,
            mode=ConversionMode(node.data(self.COL_BECOMES, ROLE_MODE)),
            platform=node.data(self.COL_PLATFORM, ROLE_PLATFORM) or "",
            output=node.data(self.COL_BECOMES, ROLE_PATH) or Path(),
            tool_options=self._options(node),
            game_group=node.text(self.COL_GAME),
            content_type=node.text(self.COL_TYPE),
            member=node.data(self.COL_FILE, ROLE_MEMBER) or "",
            source_bytes=int(size) if size and size > 0 else 0,
            label=node.data(self.COL_FILE, ROLE_LABEL) or "",
        )

    def _write(self, node: Node, item: QueueItem) -> None:
        node.setData(self.COL_FILE, ROLE_PATH, item.path)
        node.setData(self.COL_FILE, ROLE_OPTIONS, item.tool_options or {})
        node.setData(self.COL_FILE, ROLE_MEMBER, item.member)
        node.setData(self.COL_FILE, ROLE_LABEL, item.label)
        node.setText(self.COL_GAME, item.game_group)
        node.setText(self.COL_TYPE, item.content_type or disc_part(item.source_name))
        node.setData(self.COL_PLATFORM, ROLE_PLATFORM, item.platform)
        node.setData(self.COL_BECOMES, ROLE_PATH, item.output)
        node.setData(self.COL_BECOMES, ROLE_FORMAT, item.format.value if item.format else "")
        node.setData(self.COL_BECOMES, ROLE_MODE, item.mode.value)

    def _output(self, item: QueueItem) -> Path:
        if item.format is None:
            return item.path
        return output_for(item.path, item.format, item.mode, self._settings,
                          item.tool_options or {}, item.platform, item.member)

    # Adding files

    @contextmanager
    def _bulk(self) -> Iterator[None]:
        """Count the files in each folder once at the end instead of after every change."""
        if self._bulk_change:
            yield
            return
        self._bulk_change = True
        self.setUpdatesEnabled(False)
        try:
            yield
        finally:
            self._bulk_change = False
            self._count_files(None)
            self.setUpdatesEnabled(True)

    @contextmanager
    def _batch(self, settings: FormatSettings) -> Iterator[None]:
        self._settings = settings
        self._join_answers = {}
        self._card_games = {}
        forget_roms_root()
        self._reindex()
        before = self._next_id
        with self._bulk():
            yield
        if self._next_id != before:
            self._show_part_column()
            self._sort_tree()
            self.queue_changed.emit()

    def add_paths(
        self,
        paths: list[Path],
        settings: FormatSettings,
        labels: dict[Path, str] | None = None,
    ) -> tuple[int, list[str]]:
        """Add files. Returns how many rows that made and why files were skipped."""
        added = 0
        skipped: list[str] = []
        with self._batch(settings):
            for path in paths:
                items, reason = queue_items_for(
                    path, settings, label=(labels or {}).get(path, ""))
                if reason:
                    skipped.append(reason)
                    continue
                for item in items:
                    if (item.path, item.member) in self._queued:
                        continue
                    self._offer_card_folder(item)
                    self._append(item)
                    added += 1
        return added, skipped

    def add_from_list(
        self, matches: Iterable[tuple[Path, CompressionFormat, dict]], settings: FormatSettings,
    ) -> int:
        added = 0
        with self._batch(settings):
            for path, fmt, options in matches:
                if (path, "") in self._queued:
                    continue
                options = with_switch_metadata(path, fmt, dict(options))
                item = QueueItem(
                    path=path,
                    format=fmt,
                    mode=row_mode(path, fmt, options, settings),
                    output=path,
                    platform=detect_platform_format(path).platform or "",
                    tool_options=options,
                    game_group=options.get("game_group", ""),
                    content_type=options.get("content_type", ""),
                )
                item.output = self._output(item)
                self._append(item)
                added += 1
        return added

    def add_folder_tree(self, root: Path, folders: list[Path], settings: FormatSettings) -> int:
        """Add folders as places to drop files, nested as they are on disk."""
        self._settings = settings
        base = root.parent if root in folders else root
        added = 0
        for path in sorted(folders, key=lambda folder: len(folder.parts)):
            relative = path.relative_to(base)
            if relative.as_posix() in self._folders_by_key:
                continue
            self._ensure_folder(
                path.name, folder_platform(path), kind=folder_kind(path),
                parent=self._folders_by_key.get(relative.parent.as_posix()))
            added += 1
        if added:
            self._sort_tree()
            self.queue_changed.emit()
        return added

    def _offer_card_folder(self, item: QueueItem) -> None:
        """Ask whether to use a folder for this game that is already on the card."""
        options = item.tool_options or {}
        if not item.platform or options.get("disk_anchor"):
            return
        target = platform_destination(self._settings, item.platform, item.path)
        if target is None:
            return
        if target not in self._card_games:
            try:
                self._card_games[target] = [
                    path for path in target.iterdir() if is_game_folder(path) and path.is_dir()]
            except OSError:
                self._card_games[target] = []
        title = (item.game_group or strip_disc_tag(item.source_name)
                 or Path(item.source_name).stem)
        found = best_disk_game_folder(title, self._card_games[target])
        if found is None:
            return
        anchor = _resolved(found)
        if anchor not in self._join_answers:
            self._join_answers[anchor] = self._confirm_disk_join(found.name, item.display_name)
        if not self._join_answers[anchor]:
            return
        options = dict(options)
        options["disk_anchor"] = anchor
        if (found / found.name).exists():
            options["keep_name"] = True      # or it would replace the game that's there
        item.tool_options = options
        assign_to_folder(item, found.name, self._settings, platform=item.platform)

    def _confirm_disk_join(self, folder_name: str, file_label: str) -> bool:
        yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        return QMessageBox.question(
            self, "Add to existing game?",
            f'Add "{file_label}" to the existing folder\n"{folder_name}"?', yes | no, yes) == yes

    def _append(self, item: QueueItem) -> None:
        folder = self._game_folder_for(item)
        if folder is not None:
            anchor = str((item.tool_options or {}).get("disk_anchor", ""))
            if anchor and not folder.data(self.COL_FILE, ROLE_DISK_ANCHOR):
                folder.setData(self.COL_FILE, ROLE_DISK_ANCHOR, anchor)
                self._show_card_files(Path(anchor), item.platform, folder)
            assign_to_folder(item, folder.text(self.COL_FILE), self._settings,
                             platform=item.platform)
        self._new_row(item, folder or self._console_folder_for(item))
        if folder is not None:
            self._align_folder(folder)
            self._index_game(folder)

    def _new_row(self, item: QueueItem, parent: Node | None) -> Node:
        node = Node()
        node.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                      | Qt.ItemFlag.ItemIsDragEnabled)
        node.setData(self.COL_FILE, ROLE_KIND, KIND_FILE)
        node.setData(self.COL_FILE, ROLE_ID, self._next_id)
        self._by_id[self._next_id] = node
        self._next_id += 1
        self._queued.add((item.path, item.member))

        size = item.source_bytes or disc_size(item.path)
        if not (item.tool_options or {}).get("on_disk"):
            self._total_bytes += size
        for column, text, value in ((self.COL_SIZE, human_size(size), size),
                                    (self.COL_SAVED, "", -1)):
            node.setText(column, text)
            node.setData(column, ROLE_SORT, value)
            node.setFont(column, self._mono)
            node.setTextAlignment(
                column, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self._write(node, item)
        self._put(node, parent)
        self._refresh_item(node)
        self._set_status(node, item.status)
        return node

    def _show_card_files(self, disk: Path, platform: str, folder: Node) -> None:
        """Show what is already in the game's folder on the card. These rows never run."""
        for path in on_disk_members(disk):
            if (path, "") not in self._queued:
                self._new_row(QueueItem(
                    path=path, format=None, mode=ConversionMode.COMPRESS, output=path,
                    platform=platform, game_group=disk.stem, status=STATUS_ON_CARD,
                    tool_options={"game_folder": disk.name, "disk_anchor": _resolved(disk),
                                  "on_disk": True}), folder)

    # Folders

    def _game_folder_for(self, item: QueueItem) -> Node | None:
        """The game folder for a new row, created if it needs one."""
        family = str((item.tool_options or {}).get("title_family", ""))
        folder = self._games_by_family.get(family) if family else None
        if folder is None and item.game_group:
            folder = self._game_with_title(item)
        if folder is None:
            name = group_folder_name(item, self._settings)
            if not name:
                return None
            folder = self._ensure_folder(
                name, item.platform, parent=self._console_folder_for(item))
        if family:
            self._games_by_family.setdefault(family, folder)
        return folder

    def _game_with_title(self, item: QueueItem) -> Node | None:
        """A game whose title starts like this one's, renamed to the shorter of the two."""
        wanted = item.game_group.strip()
        is_base = item.content_type.casefold() == "base"
        best: tuple[str, Node] | None = None
        for folder in self._games_by_word.get(_first_word(wanted), ()):
            platform = self._folder_platform(folder)
            if platform and item.platform and platform != item.platform:
                continue
            bases = self._base_titles(folder)
            if is_base and bases:
                # Bayonetta 2 doesn't belong to Bayonetta.
                shared = [name for name in bases if name.casefold() == wanted.casefold()]
            else:
                shared = [name for name in (Path(folder.text(self.COL_FILE)).stem, *bases)
                          if titles_share_game(wanted, name)]
            for name in shared:
                title = canonical_title(wanted, name)
                if best is None or len(title) < len(best[0]):
                    best = title, folder
        if best is None:
            return None
        title, folder = best
        if not folder.data(self.COL_FILE, ROLE_DISK_ANCHOR):
            self._rename_node(
                folder, f"{title}{Path(folder.text(self.COL_FILE)).suffix}")
        return folder

    def _base_titles(self, folder: Node) -> list[str]:
        return [node.text(self.COL_GAME).strip() for node in self._files_in(folder)
                if node.text(self.COL_TYPE).casefold() == "base" and node.text(self.COL_GAME)]

    def _index_game(self, folder: Node) -> None:
        """Remember the words this game can be found by."""
        for title in (folder.text(self.COL_FILE), *self._base_titles(folder)):
            games = self._games_by_word.setdefault(_first_word(Path(title).stem), [])
            if folder not in games:
                games.append(folder)
        for node in self._files_in(folder):
            if family := self._options(node).get("title_family"):
                self._games_by_family.setdefault(str(family), folder)

    def _console_folder_for(self, item: QueueItem) -> Node | None:
        """The console's heading: the folder the file is in, or one for its platform."""
        for part in reversed(item.path.parts[:-1]):
            if FOLDER_TO_PLATFORM.get(part.lower()) == item.platform:
                found = self._folders_by_name.get(part.lower())
                if found is not None and not self.is_game(found):
                    return found
        return self._console_folder(item.platform)

    def _console_folder(self, platform: str) -> Node | None:
        if not platform:
            return None
        names = ESDE_PLATFORM_FOLDERS.get(platform, (platform,))
        for name in names:
            found = self._folders_by_name.get(name)
            if found is not None and self._folder_platform(found) == platform:
                return found
        return self._ensure_folder(names[0], platform, kind="platform")

    def _key(self, name: str, parent: Node | None) -> str:
        return f"{parent.data(self.COL_FILE, ROLE_FOLDER_KEY)}/{name}" if parent else name

    def _ensure_folder(self, name: str, platform: str = "", *, parent: Node | None = None,
                       kind: str = "game") -> Node:
        key = self._key(name, parent)
        found = self._folders_by_key.get(key)
        if found is not None:
            return found
        node = Node()
        flags = (Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                 | Qt.ItemFlag.ItemIsDropEnabled)
        node.setFlags(flags | Qt.ItemFlag.ItemIsDragEnabled if kind == "game" else flags)
        font = node.font(self.COL_FILE)
        font.setBold(True)
        node.setFont(self.COL_FILE, font)
        node.setText(self.COL_FILE, name)
        node.setText(self.COL_PLATFORM, platform_label(platform))
        node.setFont(self.COL_SIZE, self._mono)
        node.setTextAlignment(
            self.COL_SIZE, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._show_total(node, 0, 0)
        node.setData(self.COL_FILE, ROLE_KIND, KIND_FOLDER)
        node.setData(self.COL_FILE, ROLE_FOLDER_KIND, kind)
        node.setData(self.COL_FILE, ROLE_FOLDER_KEY, key)
        node.setData(self.COL_FILE, ROLE_PLATFORM, platform)
        self._remember_folder(node)
        self._put(node, parent)
        node.setExpanded(True)
        return node

    def _remember_folder(self, node: Node) -> None:
        self._folders_by_key[node.data(self.COL_FILE, ROLE_FOLDER_KEY)] = node
        self._folders_by_name.setdefault(node.text(self.COL_FILE).lower(), node)

    def _forget_folder(self, node: Node) -> None:
        for index, key in ((self._folders_by_key, node.data(self.COL_FILE, ROLE_FOLDER_KEY)),
                           (self._folders_by_name, node.text(self.COL_FILE).lower())):
            if index.get(key) is node:
                del index[key]

    def _rename_node(self, folder: Node, name: str) -> None:
        if folder.text(self.COL_FILE) == name:
            return
        self._forget_folder(folder)
        above, slash, _old = folder.data(self.COL_FILE, ROLE_FOLDER_KEY).rpartition("/")
        folder.setText(self.COL_FILE, name)
        folder.setData(self.COL_FILE, ROLE_FOLDER_KEY, f"{above}{slash}{name}")
        self._remember_folder(folder)

    def _reindex(self) -> None:
        """Rebuild everything that is looked up by path, id or name."""
        self._queued.clear()
        self._by_id.clear()
        self._folders_by_key.clear()
        self._folders_by_name.clear()
        self._games_by_family.clear()
        self._games_by_word.clear()
        self._total_bytes = 0
        for node in self._walk():
            if self.is_folder(node):
                self._remember_folder(node)
                if self.is_game(node):
                    self._index_game(node)
                continue
            item = self.read(node)
            self._queued.add((item.path, item.member))
            self._by_id[node.data(self.COL_FILE, ROLE_ID)] = node
            if not self._on_card(node):
                self._total_bytes += item.source_bytes

    def _put(self, node: Node, parent: Node | None) -> None:
        if parent is None:
            self.addTopLevelItem(node)
        else:
            parent.addChild(node)
            parent.setExpanded(True)
            self._refresh_count(parent)

    def _take(self, node: Node) -> None:
        parent = node.parent()
        if parent is None:
            self.takeTopLevelItem(self.indexOfTopLevelItem(node))
        else:
            parent.removeChild(node)
            self._refresh_count(parent)

    def _move(self, node: Node, parent: Node | None) -> None:
        if node.parent() is parent and (parent is not None or self.indexOfTopLevelItem(node) >= 0):
            return
        expanded = node.isExpanded()
        self._take(node)
        if self.is_folder(node):
            self._forget_folder(node)
            node.setData(self.COL_FILE, ROLE_FOLDER_KEY,
                         self._key(node.text(self.COL_FILE), parent))
            self._remember_folder(node)
        self._put(node, parent)
        node.setExpanded(expanded)

    def _refresh_count(self, folder: Node | None) -> None:
        while folder is not None and not self._bulk_change:
            files = [node for node in self._walk(folder) if self.is_file(node)]
            self._show_total(folder, len(files), sum(map(self._size, files)))
            folder = folder.parent()

    def _size(self, node: Node) -> int:
        return node.data(self.COL_SIZE, ROLE_SORT) or 0

    def _count_files(self, folder: Node | None) -> tuple[int, int]:
        """Update the number and size of the files on every folder below `folder`."""
        count = size = 0
        for node in self._children(folder):
            if self.is_file(node):
                count, size = count + 1, size + self._size(node)
            else:
                inside, bytes_inside = self._count_files(node)
                self._show_total(node, inside, bytes_inside)
                count, size = count + inside, size + bytes_inside
        return count, size

    def _show_total(self, folder: Node, count: int, size: int) -> None:
        folder.setText(self.COL_STATUS, counted(count, "file") if count else _EMPTY_FOLDER)
        folder.setText(self.COL_SIZE, human_size(size) if size else "")
        self._colour_folder(folder)

    def _colour_folder(self, folder: Node) -> None:
        for column in (self.COL_PLATFORM, self.COL_SIZE, self.COL_STATUS):
            folder.setForeground(column, QBrush(theme.color("textThird")))

    def _is_empty(self, folder: Node) -> bool:
        return not any(self.is_file(node) for node in self._walk(folder))

    def _align_folder(self, folder: Node) -> None:
        """Name a game folder after its main file and show what its files have in common."""
        if not self.is_game(folder):
            return
        files = self._files_in(folder)
        if not folder.data(self.COL_FILE, ROLE_DISK_ANCHOR):
            name = next((item.output.parent.name for item in map(self.read, files)
                         if is_game_folder(item.output.parent)
                         and item.content_type.lower() not in ("update", "dlc")), "")
            if name and name != folder.text(self.COL_FILE):
                self._rename_node(folder, name)
                for node in files:
                    item = self.read(node)
                    self._write(node, assign_to_folder(item, name, self._settings))
                    self._refresh_item(node)

        platforms = {node.data(self.COL_PLATFORM, ROLE_PLATFORM) for node in files} - {"", None}
        if len(platforms) == 1:
            platform = platforms.pop()
            folder.setData(self.COL_FILE, ROLE_PLATFORM, platform)
            folder.setText(self.COL_PLATFORM, platform_label(platform))
        labels = {node.text(self.COL_BECOMES) for node in files if not self._on_card(node)}
        folder.setText(self.COL_BECOMES, labels.pop() if len(labels) == 1
                       else "Mixed" if labels else "")

    def _sort_name(self, node: Node) -> str:
        name = node.text(self.COL_FILE)
        if node.data(self.COL_FILE, ROLE_FOLDER_KIND) == "platform":
            name = platform_label(self._folder_platform(node)) or name
        return name.casefold()

    def _sort_tree(self) -> None:
        """Sort by name, with empty folders last."""
        folders = self.folders()
        # Taking an item out of the tree collapses it.
        expanded = [folder for folder in folders if folder.isExpanded()]
        for parent in (None, *folders):
            nodes = self._children(parent)
            ordered = sorted(nodes, key=lambda node: (
                self.is_folder(node) and self._is_empty(node), self._sort_name(node)))
            if nodes == ordered:
                continue
            if parent is None:
                while self.topLevelItemCount():
                    self.takeTopLevelItem(0)
                self.addTopLevelItems(ordered)
            else:
                parent.takeChildren()
                parent.addChildren(ordered)
        for folder in expanded:
            folder.setExpanded(True)

    def apply_empty_folder_setting(self) -> int:
        """Remove empty folders unless they should be shown. Returns how many."""
        removed = 0
        if not self._settings.show_empty_folders:
            with self._bulk():
                for folder in reversed(self.folders()):
                    if self._is_empty(folder):
                        self._forget_folder(folder)
                        self._take(folder)
                        removed += 1
        self._sort_tree()
        return removed

    def _show_part_column(self) -> None:
        self.setColumnHidden(
            self.COL_TYPE, not any(node.text(self.COL_TYPE) for node in self.files()))

    def _tree_changed(self) -> None:
        self._show_part_column()
        self.apply_empty_folder_setting()
        self.queue_changed.emit()

    # Showing a row

    def _refresh_item(self, node: Node) -> None:
        item = self.read(node)
        item.output = self._output(item)
        node.setData(self.COL_BECOMES, ROLE_PATH, item.output)

        name = item.display_name
        if self.is_folder(node.parent()):
            name = name.rsplit("/", 1)[-1] if item.member else item.source_name
        node.setText(self.COL_FILE, name)
        node.setText(self.COL_PLATFORM, platform_label(item.platform) or _NO_PLATFORM)
        node.setToolTip(self.COL_PLATFORM, (
            "The console this is for. It decides the format and the folder. Click to change it."
            if item.platform else
            "The app couldn't tell which console this is for, so the result goes next to the "
            "original. Click to choose one."))
        if self._is_switch(node):
            node.setToolTip(self.COL_TYPE, (
                "Guessed from the file name. Click to change it. The game's folder is named "
                "after the base game."))

        becomes, tip = self._becomes(item)
        node.setText(self.COL_BECOMES, becomes)
        node.setToolTip(self.COL_BECOMES, tip)
        node.setToolTip(self.COL_FILE, f"{item.path}\n\n{tip}")
        self._colour_row(node)

    def _becomes(self, item: QueueItem) -> tuple[str, str]:
        """Text and tooltip of the Becomes cell."""
        if item.format is None:
            return "", "Already in this game's folder."
        info = format_info(item.format)
        if (item.output == item.path and not item.member
                and item.mode is not ConversionMode.DECOMPRESS
                and item.format is not CompressionFormat.NDS_TRIM):
            return BECOMES_NOTHING, (
                f"This is already a {item.path.suffix.lstrip('.')} in the right folder. To copy "
                "it somewhere else, choose a card or a handheld at the bottom of the window.")
        if item.mode is ConversionMode.MOVE:
            text, tip = "Move", "Copied without converting it."
        elif item.mode is ConversionMode.DECOMPRESS:
            text, tip = info.reverse, "Turned back into the original file."
        elif item.format in _SHOW_EXTENSION:
            text, tip = item.output.suffix.lstrip(".").upper(), info.plain
        else:
            text, tip = info.label, info.plain
        return text, f"{tip}\n\nGoes to:\n{item.output}"

    def _colour_row(self, node: Node) -> None:
        def colour(column: int, name: str) -> None:
            node.setForeground(column, QBrush(theme.color(name)))

        becomes = node.text(self.COL_BECOMES)
        colour(self.COL_BECOMES, {"?": "warn", BECOMES_NOTHING: "textThird"}.get(becomes, "text"))
        colour(self.COL_STATUS, STATUS_COLOURS.get(node.text(self.COL_STATUS), "text"))
        # Not in the way, because the heading above has it too.
        colour(self.COL_PLATFORM,
               "textThird" if node.data(self.COL_PLATFORM, ROLE_PLATFORM) else "warn")
        saved = node.data(self.COL_SAVED, ROLE_SORT) or 0
        if node.text(self.COL_SAVED):
            colour(self.COL_SAVED, "ok" if saved > 0 else "warn" if saved < 0 else "text")

    def refresh_colours(self) -> None:
        for node in self._walk():
            if self.is_file(node):
                self._colour_row(node)
            else:
                self._colour_folder(node)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        if self.topLevelItemCount():
            return
        area = QRectF(self.viewport().rect())
        painter = QPainter(self.viewport())
        # A shelf of the consoles the app knows, in two rows.
        per_row = (len(tabs.TABS) + 1) // 2
        left = area.center().x() - per_row * _SHELF_STEP / 2
        top = area.center().y() - _SHELF_HEIGHT * 2
        for number, platform in enumerate(tabs.TABS):
            row, column = divmod(number, per_row)
            tabs.draw(painter, QRectF(left + column * _SHELF_STEP, top + row * _SHELF_HEIGHT,
                                      _SHELF_STEP - 2, _SHELF_HEIGHT - 2), platform)
        painter.setPen(theme.color("textSecond"))
        area.setTop(top + 2 * _SHELF_HEIGHT + 14)
        painter.drawText(area, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                         _EMPTY_QUEUE)

    def drawRow(self, painter: QPainter, option: Any, index: QModelIndex) -> None:
        if index.siblingAtColumn(self.COL_FILE).data(ROLE_FOLDER_KIND) == "platform":
            band = theme.color("text")
            band.setAlpha(14)
            painter.fillRect(QRect(0, option.rect.top(), self.viewport().width(),
                                   option.rect.height()), band)
        super().drawRow(painter, option, index)

    def _set_status(self, node: Node, status: str, message: str = "") -> None:
        failed = status == STATUS_FAILED
        node.setText(self.COL_STATUS, status)
        node.setData(self.COL_STATUS, ROLE_FAILURE, message if failed else None)
        if failed:
            message = explain_failure(message).summary
        node.setToolTip(self.COL_STATUS,
                        f"{message}\nClick to see what to do." if failed else message)
        if message:
            node.setToolTip(self.COL_FILE, message)
        self._colour_row(node)

    def update_status(self, row_id: int, status: str, message: str = "") -> None:
        node = self._by_id.get(row_id)
        if node is not None:
            self._set_status(node, status, message)

    def record_result(self, row_id: int, before: int, after: int) -> None:
        node = self._by_id.get(row_id)
        if node is None:
            return
        if before <= 0 or after <= 0:
            node.setText(self.COL_SAVED, "-")
            return
        percent = (before - after) * 100 / before
        node.setText(self.COL_SAVED, f"{percent:.0f}%" if percent >= 0 else f"+{-percent:.0f}%")
        node.setData(self.COL_SAVED, ROLE_SORT, percent)
        node.setToolTip(self.COL_SAVED, f"{human_size(before)} before, {human_size(after)} now")
        self._colour_row(node)

    # Changing rows

    def set_locked(self, locked: bool) -> None:
        """No changes while the queue is running."""
        self._locked = locked

    def apply_settings(self, settings: FormatSettings) -> None:
        self._settings = settings
        forget_roms_root()
        if not settings.game_folders:
            with self._bulk():
                self._undo_game_folders()
        for node in self.files():
            if not node.data(self.COL_BECOMES, ROLE_PICKED) and not self._on_card(node):
                self._pick_mode(node)
            self._refresh_item(node)
        for folder in self.folders():
            self._align_folder(folder)
        self.apply_empty_folder_setting()

    def _undo_game_folders(self) -> None:
        """Take files out of folders that only exist because of the game folder setting."""
        for node in self.files():
            game = node.parent()
            options = self._options(node)
            if game is None or not self.is_game(game) or options.get("disk_anchor"):
                continue
            del options["game_folder"]
            node.setData(self.COL_FILE, ROLE_OPTIONS, options)
            self._move(node, game.parent())

    def _pick_mode(self, node: Node) -> None:
        """Convert, open or move, depending on the file and where games go."""
        item = self.read(node)
        if item.format is not None:
            source = Path(item.source_name) if item.member else item.path
            mode = row_mode(source, item.format, item.tool_options or {}, self._settings,
                            item.member)
            node.setData(self.COL_BECOMES, ROLE_MODE, mode.value)
        node.setData(self.COL_BECOMES, ROLE_PICKED, False)

    def _change(self, nodes: Iterable[Node], change: Callable[[Node], bool]) -> None:
        """Run `change` on each row, then update the rows it returned True for."""
        changed = [node for node in nodes if not self._on_card(node) and change(node)]
        for node in changed:
            self._refresh_item(node)
            self._set_status(node, STATUS_READY)
        for game in {id(node.parent()): node.parent() for node in changed}.values():
            if self.is_game(game):
                self._align_folder(game)
        with self._bulk():
            for node in changed:
                self._go_to_console(node)
        self._tree_changed()

    def _set_format(self, node: Node, fmt: CompressionFormat, extra: dict | None = None) -> None:
        old = self._options(node)
        options = {key: old[key] for key in _FILE_OPTIONS if key in old}
        options.update(self._settings.for_format(fmt))
        options.update(extra or {})
        node.setData(self.COL_FILE, ROLE_OPTIONS, options)
        node.setData(self.COL_BECOMES, ROLE_FORMAT, fmt.value)
        self._pick_mode(node)

    def set_format(self, nodes: list[Node], fmt: CompressionFormat) -> None:
        def change(node: Node) -> bool:
            # The selection can also hold files this format isn't for.
            if fmt not in {info.format for info in self.accepted_formats(node)}:
                return False
            self._set_format(node, fmt)
            return True

        self._change(nodes, change)

    def set_mode(self, nodes: list[Node], mode: ConversionMode) -> None:
        def change(node: Node) -> bool:
            item = self.read(node)
            if item.format is None or (mode is ConversionMode.DECOMPRESS and (
                    item.member or not can_reverse(item.path, item.format))):
                return False
            node.setData(self.COL_BECOMES, ROLE_MODE, mode.value)
            node.setData(self.COL_BECOMES, ROLE_PICKED, True)
            return True

        self._change(nodes, change)

    def _set_platform(self, node: Node, platform: str) -> bool:
        node.setData(self.COL_PLATFORM, ROLE_PLATFORM, platform)
        preset = PRESETS.get(platform)
        if preset is not None and preset.format in {
                info.format for info in self.accepted_formats(node)}:
            self._set_format(node, preset.format, preset.options)
        return True

    def set_platform(self, nodes: list[Node], platform: str) -> None:
        self._change(nodes, lambda node: self._set_platform(node, platform))

    def set_part(self, nodes: list[Node], part: ContentType) -> None:
        def change(node: Node) -> bool:
            if not self._is_switch(node):
                return False
            node.setData(self.COL_FILE, ROLE_OPTIONS,
                         {**self._options(node), "content_type": part.value})
            node.setText(self.COL_TYPE, part.value)
            return True

        self._change(nodes, change)

    def apply_format_options(self, fmt: CompressionFormat, options: dict) -> int:
        """Use new settings for all rows with this format. Returns how many there are."""
        nodes = [node for node in self.files() if self.read(node).format is fmt]
        for node in nodes:
            node.setData(self.COL_FILE, ROLE_OPTIONS, {**self._options(node), **options})
            self._refresh_item(node)
        return len(nodes)

    def _go_to_console(self, node: Node) -> None:
        """Move the row, or its whole game, below the console it's for."""
        parent = node.parent()
        if parent is not None and self.is_game(parent):
            if parent.data(self.COL_FILE, ROLE_DISK_ANCHOR):
                return
            node, parent = parent, parent.parent()
            platforms = {file.data(self.COL_PLATFORM, ROLE_PLATFORM)
                         for file in self._files_in(node)}
            platform = platforms.pop() if len(platforms) == 1 else ""
        else:
            platform = node.data(self.COL_PLATFORM, ROLE_PLATFORM)
        if platform and (parent is None or self._folder_platform(parent) != platform):
            self._move(node, self._console_folder(platform))

    # Moving rows between folders

    def _fit(self, node: Node) -> None:
        """Adapt a row to the folder it was moved to."""
        item = self.read(node)
        parent = node.parent()
        if parent is None:
            unassign(item, self._settings)
        elif self.is_game(parent):
            assign_to_folder(item, parent.text(self.COL_FILE), self._settings,
                             platform=self._folder_platform(parent))
        else:
            platform = self._folder_platform(parent)
            unassign(item, self._settings)
            if platform and platform != item.platform:
                self._write(node, item)
                self._set_platform(node, platform)
                item = self.read(node)
                item.output = self._output(item)
            if self._settings.game_folders and (name := group_folder_name(item, self._settings)):
                game = self._ensure_folder(name, item.platform, parent=parent)
                self._move(node, game)
                assign_to_folder(item, game.text(self.COL_FILE), self._settings)
        self._write(node, item)
        self._refresh_item(node)
        self._align_folder(node.parent() or node)

    def last_id(self) -> int:
        """Rows added later have a higher id."""
        return self._next_id - 1

    def adopt(self, folder: Node, after: int) -> int:
        """Put the rows added since `after` into a game, if they are for its console."""
        platform = self._folder_platform(folder)
        joined = 0
        for row_id in range(after + 1, self._next_id):
            node = self._by_id.get(row_id)
            if node is None or self._on_card(node) or node.parent() is folder:
                continue
            if platform and self.read(node).platform not in ("", platform):
                continue
            self._move(node, folder)
            self._fit(node)
            joined += 1
        if joined:
            self._tree_changed()
        return joined

    def merge_game_folders(self, source: Node, target: Node) -> None:
        """Move all files of one game into another for the same console."""
        ours, theirs = self._folder_platform(source), self._folder_platform(target)
        if source is target or (ours and theirs and ours != theirs):
            return
        for node in self._files_in(source):
            self._move(node, target)
            self._fit(node)
        self._forget_folder(source)
        self._take(source)
        self._tree_changed()

    def ask_rename(self, folder: Node) -> None:
        name, ok = QInputDialog.getText(
            self, "Rename game folder", "Name, without the extension:",
            text=Path(folder.text(self.COL_FILE)).stem)
        if ok and name.strip():
            self.rename_game(folder, name.strip())

    def rename_game(self, folder: Node, title: str) -> bool:
        """Rename a game, and its folder on the card if it has one there."""
        old = folder.text(self.COL_FILE)
        stem = safe_folder_name(title)
        name = f"{stem}{Path(old).suffix}"
        if self._locked or not stem or name == old:
            return False
        old_disk = anchor = folder.data(self.COL_FILE, ROLE_DISK_ANCHOR) or ""
        if anchor and Path(anchor).is_dir():
            try:
                anchor = _resolved(rename_game_folder(Path(anchor), stem))
            except OSError as exc:
                QMessageBox.warning(self, "Could not rename",
                                    f"The folder on the card could not be renamed.\n\n{exc}")
                return False
            folder.setData(self.COL_FILE, ROLE_DISK_ANCHOR, anchor)
        self._rename_node(folder, name)
        for node in self._files_in(folder):
            item = self.read(node)
            if anchor:
                item.tool_options = {**(item.tool_options or {}), "disk_anchor": anchor}
                if _resolved(item.path.parent) == old_disk:
                    # The main file was renamed along with the folder.
                    item.path = Path(anchor) / (name if item.path.name == old else item.path.name)
            self._write(node, assign_to_folder(item, name, self._settings))
            self._refresh_item(node)
        self._align_folder(folder)
        self._reindex()
        self.queue_changed.emit()
        return True

    # Removing rows

    def _selected_files(self) -> list[Node]:
        found: dict[int, Node] = {}
        for node in self.selectedItems():
            for file in (node, *self._walk(node)):
                if self.is_file(file):
                    found[id(file)] = file
        return list(found.values())

    def selected_file_count(self) -> int:
        return len(self._selected_files())

    def remove_selected(self) -> None:
        if self._locked:
            return
        folders = [node for node in self.selectedItems() if self.is_folder(node)]
        with self._bulk():
            for node in (*self._selected_files(), *folders):
                self._take(node)
        self._reindex()
        self._tree_changed()

    def clear_queue(self) -> None:
        self.clear()
        self._drop_hover = None
        self._reindex()
        self.queue_changed.emit()

    # Drag and drop

    @staticmethod
    def dropped_paths(event: Any) -> list[Path]:
        """Files and folders dragged in from outside the app."""
        return [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]

    def _from_outside(self, event: Any) -> bool:
        return event.source() is not self and bool(self.dropped_paths(event))

    def _folder_at(self, event: Any) -> Node | None:
        node = self.itemAt(event.position().toPoint())
        return node.parent() if node is not None and self.is_file(node) else node

    def dragEnterEvent(self, event: Any) -> None:
        # Qt only accepts the queue's own rows here.
        if self._from_outside(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event: Any) -> None:
        if self._from_outside(event):
            folder = self._folder_at(event)
            self._highlight(folder if self.is_game(folder) else None)
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.acceptProposedAction()

    def dragLeaveEvent(self, event: Any) -> None:
        self._highlight(None)
        super().dragLeaveEvent(event)

    def _highlight(self, folder: Node | None) -> None:
        """Show which game the dragged files would go to."""
        if folder is self._drop_hover:
            return
        tint = theme.color("accent")
        tint.setAlpha(40)
        for node, brush in ((self._drop_hover, None), (folder, QBrush(tint))):
            if node is not None:
                for column in range(self.columnCount()):
                    node.setData(column, Qt.ItemDataRole.BackgroundRole, brush)
        self._drop_hover = folder

    def dropEvent(self, event: Any) -> None:
        self._highlight(None)
        if self._locked:
            event.ignore()
            return
        folder = self._folder_at(event)
        if self._from_outside(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            paths = [path for path in self.dropped_paths(event) if path.exists()]
            if paths:
                self.paths_dropped.emit(paths, folder if self.is_game(folder) else None)
            return
        # With MoveAction Qt would remove the rows after this.
        event.setDropAction(Qt.DropAction.IgnoreAction)
        event.accept()
        self._drop_rows(self.selectedItems(), folder)

    def _drop_rows(self, nodes: list[Node], folder: Node | None) -> None:
        games = [node for node in nodes if self.is_game(node)]
        if games and folder is not None and self.is_game(folder):
            for game in games:
                self.merge_game_folders(game, folder)
            return
        for node in nodes:
            if not self.is_file(node):
                continue
            old = node.parent()
            self._move(node, folder)
            self._fit(node)
            if folder is None:
                self._go_to_console(node)
            if old is not None:
                self._align_folder(old)
        self._tree_changed()

    # Menus

    def _is_switch(self, node: Node) -> bool:
        item = self.read(node)
        return item.format is not None and (
            item.platform == "switch" or is_switch_rom(Path(item.source_name)))

    def switch_files(self, nodes: list[Node]) -> list[Node]:
        return [node for node in nodes if self._is_switch(node)]

    def targets(self, node: Node) -> list[Node]:
        """Files that a click on `node` applies to.

        With several rows selected that is all of them, and for a game it's the files in it.
        """
        selected = self.selectedItems()
        nodes = selected if node in selected else [node]
        if self.is_file(node):
            return [each for each in nodes if self.is_file(each)]
        return [file for each in nodes if self.is_game(each) for file in self._files_in(each)]

    def _cell_targets(self, node: Node, column: int) -> list[Node]:
        nodes = [each for each in self.targets(node) if not self._on_card(each)]
        return self.switch_files(nodes) if column == self.COL_TYPE else nodes

    def explain_failure(self, node: Node) -> None:
        self.failure_clicked.emit(node.data(self.COL_FILE, ROLE_ID))

    def _on_item_clicked(self, node: Node, column: int) -> None:
        if column == self.COL_STATUS and self.is_failed(node):
            self.explain_failure(node)
        elif column in self._HAS_MENU and not self._locked:
            nodes = self._cell_targets(node, column)
            if nodes:
                below = self.visualRect(self.indexFromItem(node, column)).bottomLeft()
                queue_menu.show_cell_menu(
                    self, column, nodes, self.viewport().mapToGlobal(below))

    def _show_menu(self, position: QPoint) -> None:
        if not self._locked:
            queue_menu.show_context_menu(
                self, self.itemAt(position), self.viewport().mapToGlobal(position))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        node, column = self.itemAt(event.position().toPoint()), self.columnAt(event.pos().x())
        clickable = node is not None and (
            self.is_failed(node) if column == self.COL_STATUS
            else column in self._HAS_MENU and bool(self._cell_targets(node, column)))
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if clickable
                                  else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)
