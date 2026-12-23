"""The toolbar icons, in the colours of the theme.

The SVG files use `currentColor`, which is replaced before drawing.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt
from PySide6.QtGui import QIcon, QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import QPushButton

from aynthor.ui import theme
from aynthor.ui.theme import ASSETS

ICONS = ASSETS / "icons"
_BUTTON_ICON = QSize(21, 16)     # the icon and the space after it


# Bytes and not a pixmap, because this cache outlives the QApplication and Qt crashes when a
# pixmap is freed after it.
@lru_cache(maxsize=512)
def _png(path: str, colour: str, size: int) -> bytes:
    data = Path(path).read_bytes()
    if colour:
        data = data.replace(b"currentColor", colour.encode("ascii"))
    source = QBuffer()
    source.setData(QByteArray(data))
    source.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(source, QByteArray(b"svg"))
    reader.setScaledSize(QSize(size, size))
    image = reader.read()
    out = QBuffer()
    out.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(out, "PNG")
    return bytes(out.data())


def _render(path: str, colour: str, size: int) -> QPixmap:
    pixmap = QPixmap()
    pixmap.loadFromData(_png(path, colour, size), "PNG")
    return pixmap


def names() -> list[str]:
    """All icons."""
    return sorted(path.stem for path in ICONS.glob("*.svg"))


def _svg(name: str) -> str:
    """Raises for a name that doesn't exist."""
    path = ICONS / f"{name}.svg"
    if not path.is_file():
        raise FileNotFoundError(f"No icon named {name!r}. Available: {', '.join(names())}")
    return str(path)


def set_button_icon(button: QPushButton, name: str) -> None:
    """Give a button an icon, with more space before its text than Qt leaves."""
    path = _svg(name)
    area = _BUTTON_ICON if button.text() else QSize(16, 16)
    result = QIcon()
    for ratio in (1, 1.25, 1.5, 2, 3):
        for mode, ink in ((QIcon.Mode.Normal, "text"), (QIcon.Mode.Disabled, "textThird")):
            # Before the painter, because Qt crashes if an error leaves one open.
            drawn = _render(path, theme.token(ink), round(16 * ratio))
            canvas = QPixmap(round(area.width() * ratio), round(area.height() * ratio))
            canvas.fill(Qt.GlobalColor.transparent)
            painter = QPainter(canvas)
            painter.drawPixmap(0, 0, drawn)
            painter.end()
            result.addPixmap(canvas, mode)
    button.setIcon(result)
    button.setIconSize(area)
