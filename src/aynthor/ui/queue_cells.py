"""How the cells of the queue are stored and drawn."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QPointF, QRectF, Qt
from PySide6.QtGui import QFont, QPainter, QPen
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from aynthor.core.presets import platform_label
from aynthor.ui import tabs, theme

_USER = Qt.ItemDataRole.UserRole

ROLE_PATH = _USER
ROLE_OPTIONS = _USER + 1
ROLE_SORT = _USER + 2
ROLE_FORMAT = _USER + 3
ROLE_MODE = _USER + 4
ROLE_PLATFORM = _USER + 5
ROLE_MEMBER = _USER + 6
ROLE_LABEL = _USER + 7
ROLE_KIND = _USER + 8
ROLE_ID = _USER + 9
ROLE_FOLDER_KIND = _USER + 10
ROLE_FOLDER_KEY = _USER + 11
ROLE_DISK_ANCHOR = _USER + 12
ROLE_FAILURE = _USER + 13
# True once the user has chosen Move, Open or Convert for the row. Other rows follow the
# destination.
ROLE_PICKED = _USER + 14

KIND_FILE = "file"
KIND_FOLDER = "folder"

STATUS_READY = "Ready"
STATUS_WORKING = "Working..."
STATUS_SENDING = "Sending"
STATUS_DONE = "Done"
STATUS_FAILED = "Failed"
STATUS_SKIPPED = "Skipped"
STATUS_ON_CARD = "Already there"
STATUS_COLOURS = {
    STATUS_DONE: "ok", STATUS_FAILED: "error", STATUS_READY: "textThird",
    STATUS_SKIPPED: "textThird", STATUS_ON_CARD: "textThird",
}

BECOMES_NOTHING = "Already done"

_LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
_RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def status_kind(text: str) -> tuple[str, int]:
    """How to draw a status, and the percentage if it is a progress bar."""
    if text.endswith("%") and text[:-1].isdigit():
        return "progress", max(0, min(100, int(text[:-1])))
    return ("failed" if text == STATUS_FAILED else "plain"), 0


class _Cell(QStyledItemDelegate):
    def draw_empty(self, painter: QPainter, option: QStyleOptionViewItem,
                   index: QModelIndex) -> QStyleOptionViewItem:
        """Draw the cell without its text, so selection and hover still show."""
        cell = QStyleOptionViewItem(option)
        self.initStyleOption(cell, index)
        cell.text = ""
        if cell.widget is not None:
            cell.widget.style().drawControl(
                QStyle.ControlElement.CE_ItemViewItem, cell, painter, cell.widget)
        # Where Qt centres its own text, which is above the line at the bottom.
        cell.rect.adjust(0, 0, 0, -1)
        return cell


def is_heading(index: QModelIndex) -> bool:
    """True for a console's row, as opposed to a game or a file."""
    return index.siblingAtColumn(0).data(ROLE_FOLDER_KIND) == "platform"


class FileCell(_Cell):
    """The file's name, or a console's tab and name."""

    # File names start where the console's name does.
    INDENT = tabs.WIDTH - 22

    def paint(self, painter: QPainter, option: QStyleOptionViewItem,
              index: QModelIndex) -> None:
        cell = self.draw_empty(painter, option, index)
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        area = QRectF(cell.rect).adjusted(8, 0, -8, 0)
        painter.save()
        painter.setPen(theme.color("text"))
        if is_heading(index):
            self._draw_heading(painter, cell, area, text, index.data(ROLE_PLATFORM) or "")
        else:
            if index.parent().isValid():
                area.adjust(self.INDENT, 0, 0, 0)
            painter.setFont(cell.font)
            painter.drawText(area, _LEFT, painter.fontMetrics().elidedText(
                text, Qt.TextElideMode.ElideMiddle, int(area.width())))
        painter.restore()

    @staticmethod
    def _draw_heading(painter: QPainter, cell: QStyleOptionViewItem, area: QRectF,
                      folder: str, platform: str) -> None:
        if platform in tabs.TABS:
            tabs.draw(painter, QRectF(cell.rect.left(), cell.rect.top(), tabs.WIDTH,
                                      cell.rect.height() + 2), platform)
            area.adjust(tabs.WIDTH, 0, 0, 0)
        name = platform_label(platform) or folder
        painter.setFont(cell.font)
        painter.drawText(area, _LEFT, name)
        if folder.casefold() not in name.casefold():
            area.adjust(painter.fontMetrics().horizontalAdvance(f"{name} "), 0, 0, 0)
            plain = QFont(cell.font)
            plain.setBold(False)
            painter.setFont(plain)
            painter.setPen(theme.color("textThird"))
            painter.drawText(area, _LEFT, f"({folder})")


class SavedCell(_Cell):
    """How much smaller a game got. The bar is the old size, and the filled part the new one."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem,
              index: QModelIndex) -> None:
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        saved = index.data(ROLE_SORT)
        if not text.endswith("%") or not isinstance(saved, float):
            super().paint(painter, option, index)
            return
        cell = self.draw_empty(painter, option, index)
        area = QRectF(cell.rect).adjusted(8, 0, -8, 0)
        bar = QRectF(area.left(), area.center().y() - 5, area.width() - 44, 10)
        painter.save()
        painter.fillRect(bar, theme.color("subtleHover"))
        bar.setWidth(bar.width() * min(1.0, 1 - saved / 100))
        painter.fillRect(bar, theme.color("accent"))
        painter.setFont(cell.font)
        painter.setPen(theme.color("text"))
        painter.drawText(area, _RIGHT, text)
        painter.restore()


class MenuCell(_Cell):
    """A cell that opens a menu. The arrow is shown when the mouse is over the row."""

    ARROW = 18

    def paint(self, painter: QPainter, option: QStyleOptionViewItem,
              index: QModelIndex) -> None:
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        cell = self.draw_empty(painter, option, index)
        if not text:
            return
        area = QRectF(cell.rect).adjusted(10, 0, -self.ARROW, 0)
        if not is_heading(index):      # the name is already at the start of the row
            colour = index.data(Qt.ItemDataRole.ForegroundRole)
            painter.save()
            painter.setFont(cell.font)
            painter.setPen(colour.color() if colour is not None else theme.color("text"))
            painter.drawText(area, _LEFT, painter.fontMetrics().elidedText(
                text, Qt.TextElideMode.ElideRight, int(area.width())))
            painter.restore()
        if option.state & QStyle.StateFlag.State_MouseOver:
            x, y = cell.rect.right() - 13, cell.rect.center().y() - 1
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(theme.color("textSecond"), 1.2))
            painter.drawPolyline([QPointF(x, y), QPointF(x + 3.5, y + 3.5), QPointF(x + 7, y)])
            painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex):
        hint = super().sizeHint(option, index)
        hint.setWidth(hint.width() + self.ARROW)
        return hint


class StatusCell(_Cell):
    """The status, or a progress bar while the game is converted."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem,
              index: QModelIndex) -> None:
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        kind, percent = status_kind(text)
        if kind not in ("progress", "failed"):
            super().paint(painter, option, index)
            return
        cell = self.draw_empty(painter, option, index)
        area = QRectF(cell.rect).adjusted(8, 0, -8, 0)
        painter.save()
        if kind == "failed":
            font = QFont(cell.font)
            font.setUnderline(True)      # it can be clicked
            painter.setFont(font)
            painter.setPen(theme.color("error"))
            painter.drawText(area, _LEFT, text)
        else:
            bar = QRectF(area.left(), area.center().y() - 2, area.width() - 42, 4)
            painter.fillRect(bar, theme.color("strokeStrong"))
            bar.setWidth(bar.width() * percent / 100)
            painter.fillRect(bar, theme.color("accent"))
            painter.setFont(cell.font)
            painter.setPen(theme.color("text"))
            painter.drawText(area, _RIGHT, text)
        painter.restore()
