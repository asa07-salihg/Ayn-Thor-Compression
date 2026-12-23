"""The menus of the queue: right-click, and the ones behind Part, Platform and Becomes."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QTreeWidgetItem

from aynthor.core.esde import ESDE_PLATFORM_FOLDERS, PLATFORM_MENU_GROUPS
from aynthor.core.formats import can_reverse, format_info
from aynthor.core.models import ConversionMode
from aynthor.core.presets import PRESETS, platform_label
from aynthor.core.switch import ContentType

if TYPE_CHECKING:
    from aynthor.ui.queue_view import QueueTable

Nodes = list[QTreeWidgetItem]


def _add(menu: QMenu, text: str, run: Callable[[], object], *, checked: bool | None = None,
         tip: str = "") -> QAction:
    action = QAction(text, menu)
    if checked is not None:
        action.setCheckable(True)
        action.setChecked(checked)
    if tip:
        action.setToolTip(tip)
    action.triggered.connect(lambda _checked=False: run())
    menu.addAction(action)
    return action


def _menu(queue: QueueTable) -> QMenu:
    menu = QMenu(queue)
    menu.setToolTipsVisible(True)
    return menu


def add_part_actions(queue: QueueTable, menu: QMenu, nodes: Nodes) -> None:
    current = nodes[0].text(queue.COL_TYPE)
    beside = "Goes next to the base game and keeps its own name."
    for part, tip in ((ContentType.BASE, "The game's folder is named after this file."),
                      (ContentType.UPDATE, beside), (ContentType.DLC, beside)):
        _add(menu, part.value, partial(queue.set_part, nodes, part),
             checked=current == part.value, tip=tip)


def _add_move(queue: QueueTable, menu: QMenu, nodes: Nodes) -> None:
    item = queue.read(nodes[0])
    _add(menu, "Move only", lambda: queue.set_mode(nodes, ConversionMode.MOVE),
         checked=item.mode is ConversionMode.MOVE,
         tip="Copy the file to its folder without converting it.")
    menu.addSeparator()


def add_platform_actions(queue: QueueTable, menu: QMenu, nodes: Nodes) -> None:
    _add_move(queue, menu, nodes)
    item = queue.read(nodes[0])
    converting = item.mode is not ConversionMode.MOVE

    def add(to: QMenu, platform: str, tip: str) -> None:
        _add(to, platform_label(platform), lambda: queue.set_platform(nodes, platform),
             checked=converting and platform == item.platform, tip=tip)

    formats = {info.format for info in queue.accepted_formats(nodes[0])}
    likely = [preset for preset in PRESETS if preset.format in formats]
    for preset in likely:
        add(menu, preset.platform, preset.note)
    if likely:
        menu.addSeparator()
    for title, platforms in PLATFORM_MENU_GROUPS:
        group = menu.addMenu(title)
        for platform in platforms:
            known = PRESETS.get(platform)
            folders = ", ".join(ESDE_PLATFORM_FOLDERS.get(platform, (platform,)))
            lines = [known.note if known else "", f"ES-DE folder: {folders}"]
            add(group, platform, "\n".join(filter(None, lines)))


def add_format_actions(queue: QueueTable, menu: QMenu, nodes: Nodes) -> None:
    _add_move(queue, menu, nodes)
    item = queue.read(nodes[0])
    for info in queue.accepted_formats(nodes[0]):
        _add(menu, f"{info.label}    {info.platform}",
             partial(queue.set_format, nodes, info.format),
             checked=info.format == item.format and item.mode is ConversionMode.COMPRESS,
             tip=info.reason)

    if item.format is None or item.member or not can_reverse(item.path, item.format):
        return
    opening = item.mode is ConversionMode.DECOMPRESS
    menu.addSeparator()
    _add(menu, f"{format_info(item.format).reverse} instead of convert",
         lambda: queue.set_mode(nodes, ConversionMode.COMPRESS if opening
                                else ConversionMode.DECOMPRESS),
         checked=opening, tip="Turn it back into the original file.")


def show_cell_menu(queue: QueueTable, column: int, nodes: Nodes, position: QPoint) -> None:
    menu = _menu(queue)
    {
        queue.COL_TYPE: add_part_actions,
        queue.COL_PLATFORM: add_platform_actions,
        queue.COL_BECOMES: add_format_actions,
    }[column](queue, menu, nodes)
    menu.exec(position)


def show_context_menu(queue: QueueTable, node: QTreeWidgetItem | None, position: QPoint) -> None:
    menu = _menu(queue)
    if node is not None and queue.is_file(node):
        _fill_for_file(queue, menu, node)
    else:
        if node is not None and queue.is_game(node):
            _add(menu, "Rename...", lambda: queue.ask_rename(node))
            menu.addSeparator()
        _add(menu, "Expand all", queue.expandAll)
        _add(menu, "Collapse all", queue.collapseAll)
    if node is not None:
        menu.addSeparator()
        count = queue.selected_file_count()
        _add(menu, f"Remove {count} from queue" if count > 1 else "Remove from queue",
             queue.remove_selected)
    menu.exec(position)


def _fill_for_file(queue: QueueTable, menu: QMenu, node: QTreeWidgetItem) -> None:
    nodes = queue.targets(node)
    if queue.is_failed(node):
        _add(menu, "What went wrong?", lambda: queue.explain_failure(node))
        menu.addSeparator()
    if parts := queue.switch_files(nodes):
        add_part_actions(queue, menu.addMenu("Part"), parts)
    add_platform_actions(queue, menu.addMenu("Platform"), nodes)
    add_format_actions(queue, menu.addMenu("Convert to"), nodes)
    menu.addSeparator()
    fmt = queue.read(node).format
    if fmt is not None:
        _add(menu, f"{format_info(fmt).label} settings...",
             lambda: queue.settings_requested.emit(fmt))
