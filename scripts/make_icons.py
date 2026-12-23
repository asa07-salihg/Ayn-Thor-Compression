"""Make app.ico and the images for GitHub from the SVG logos.

    python scripts/make_icons.py

Run it after changing `logo.svg` or `logo-small.svg`, which is used below 40 px, or the
screenshot `docs/images/ui-dark.png`. Commit the files it writes.
"""

from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "src" / "aynthor" / "ui" / "assets"
DOCS = ROOT / "docs" / "images"

SMALL_SIZES = (16, 20, 24, 32)
LARGE_SIZES = (40, 48, 64, 128, 256)

BG = (32, 32, 32)
TITLE = (255, 255, 255)
SUBTITLE = (190, 190, 190)


def render(svg: Path, size: int):
    """The SVG drawn at `size` pixels, as a QImage."""
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QImageReader

    reader = QImageReader(str(svg), b"svg")
    reader.setScaledSize(QSize(size, size))
    image = reader.read()
    if image.isNull():
        raise SystemExit(f"Could not render {svg.name}: {reader.errorString()}")
    return image


def png_bytes(image) -> bytes:
    from PySide6.QtCore import QBuffer, QIODevice

    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise SystemExit("Could not encode PNG")
    return bytes(buffer.data())


def pack_ico(images: list[tuple[int, bytes]]) -> bytes:
    """An .ico whose entries are PNG payloads, which Windows has read since Vista."""
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = b""
    payload = b""
    for size, png in images:
        side = 0 if size >= 256 else size  # 0 means 256 in an ICONDIRENTRY
        entries += struct.pack(
            "<BBBBHHII", side, side, 0, 0, 1, 32, len(png), offset + len(payload))
        payload += png
    return header + entries + payload


def _qcolor(rgb: tuple[int, int, int], alpha: int = 255):
    from PySide6.QtGui import QColor

    return QColor(rgb[0], rgb[1], rgb[2], alpha)


_FONT_FAMILIES: tuple[str, str] | None = None


def _load_fonts() -> tuple[str, str]:
    """Family names for regular and bold text, loaded from Windows font files."""
    global _FONT_FAMILIES
    if _FONT_FAMILIES is not None:
        return _FONT_FAMILIES

    from PySide6.QtGui import QFontDatabase

    fonts = Path(r"C:\Windows\Fonts")
    regular_id = QFontDatabase.addApplicationFont(str(fonts / "segoeui.ttf"))
    bold_id = QFontDatabase.addApplicationFont(str(fonts / "segoeuib.ttf"))
    if regular_id < 0 or bold_id < 0:
        return "Inter", "Inter"      # not on Windows
    regular = QFontDatabase.applicationFontFamilies(regular_id)[0]
    bold = QFontDatabase.applicationFontFamilies(bold_id)[0]
    _FONT_FAMILIES = (regular, bold)
    return _FONT_FAMILIES


def compose_card(width: int, height: int, title_px: int):
    """The title on the left and the window on the right, cut off by the edge."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QFont, QImage, QPainter

    regular_family, bold_family = _load_fonts()
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(_qcolor(BG))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    window = QImage(str(DOCS / "ui-dark.png")).scaledToWidth(
        round(width * 0.66), Qt.TransformationMode.SmoothTransformation)
    left, top = round(width * 0.5), round(height * 0.14)
    painter.setPen(_qcolor((74, 74, 74)))
    painter.drawRect(left - 1, top - 1, window.width() + 1, window.height() + 1)
    painter.drawImage(left, top, window)

    logo_size = round(title_px * 1.6)
    margin = round(width * 0.05)
    middle = height // 2
    painter.drawImage(margin, middle - logo_size - title_px // 2,
                      render(ASSETS / "logo.svg", logo_size))
    for family, bold, size, colour, y, text in (
        (bold_family, True, title_px, TITLE, middle, "Ayn Thor Compression"),
        (regular_family, False, round(title_px * 0.5), SUBTITLE,
         middle + round(title_px * 1.5), "Compress ROMs and send them to a handheld"),
    ):
        font = QFont(family)
        font.setPixelSize(size)
        font.setBold(bold)
        painter.setFont(font)
        painter.setPen(_qcolor(colour))
        painter.drawText(QRectF(margin, y, left - margin, title_px * 1.4),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
    painter.end()
    return image


def write_docs_images() -> list[Path]:
    DOCS.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    logo = DOCS / "logo.png"
    logo.write_bytes(png_bytes(render(ASSETS / "logo.svg", 256)))
    written.append(logo)

    for name, height in (("banner.png", 400), ("social-preview.png", 640)):
        path = DOCS / name
        path.write_bytes(png_bytes(compose_card(1280, height, title_px=44)))
        written.append(path)
    return written


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication

    _application = QGuiApplication(sys.argv[:1])  # image plugins need one

    images = [(size, png_bytes(render(ASSETS / "logo-small.svg", size))) for size in SMALL_SIZES]
    images += [(size, png_bytes(render(ASSETS / "logo.svg", size))) for size in LARGE_SIZES]
    ico = ASSETS / "app.ico"
    ico.write_bytes(pack_ico(images))
    print(f"{ico.relative_to(ROOT)}  ({len(images)} sizes, {ico.stat().st_size} bytes)")

    for path in write_docs_images():
        print(f"{path.relative_to(ROOT)}  ({path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
