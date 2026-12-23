"""The coloured tab of each console, like the label on the spine of a game."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter

WIDTH = 46

TABS: dict[str, tuple[str, str]] = {
    "psx": ("PS1", "#6b7078"),
    "ps2": ("PS2", "#22409a"),
    "psp": ("PSP", "#4b5a6b"),
    "dreamcast": ("DC", "#c65a11"),
    "saturn": ("SAT", "#3b4f8f"),
    "segacd": ("MCD", "#355c7d"),
    "pcenginecd": ("PCE CD", "#a8481f"),
    "neogeocd": ("NEO CD", "#8f1d2c"),
    "3do": ("3DO", "#7a6212"),
    "pcfx": ("PC-FX", "#5c5f2e"),
    "gc": ("GC", "#5a4a9c"),
    "wii": ("WII", "#1d7f9e"),
    "wiiu": ("WII U", "#0a6f8a"),
    "n3ds": ("3DS", "#b3161f"),
    "nds": ("DS", "#66727f"),
    "switch": ("SWITCH", "#d0111b"),
    "snes": ("SNES", "#6a5aa6"),
    "megadrive": ("MD", "#3d4148"),
    "gba": ("GBA", "#473c94"),
    "gb": ("GB", "#5d6b25"),
    "gbc": ("GBC", "#7d2f86"),
    "mastersystem": ("SMS", "#a31f2b"),
    "gamegear": ("GG", "#2c5c8a"),
    "sega32x": ("32X", "#7d6a10"),
    "pcengine": ("PCE", "#b4531c"),
    "sg-1000": ("SG", "#2f6d5b"),
    "fbneo": ("FBN", "#946a08"),
    "mame": ("MAME", "#2d6f8f"),
    "arcade": ("ARC", "#8a5a10"),
}

_FONTS = ["Bahnschrift", "Inter", "Segoe UI", "DejaVu Sans"]


def draw(painter: QPainter, area: QRectF, platform: str) -> None:
    """Fill `area` with the console's colour and write its short name on it."""
    text, colour = TABS[platform]
    font = QFont(_FONTS)
    font.setPixelSize(12)
    font.setBold(True)
    too_wide = QFontMetricsF(font).horizontalAdvance(text) / (area.width() - 6)
    if too_wide > 1:
        font.setPixelSize(max(8, int(12 / too_wide)))
    painter.save()
    painter.fillRect(area, QColor(colour))
    painter.setFont(font)
    painter.setPen(Qt.GlobalColor.white)
    painter.drawText(area, Qt.AlignmentFlag.AlignCenter, text)
    painter.restore()
