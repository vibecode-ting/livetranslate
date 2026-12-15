"""Vector app icon builder and multi-size Windows .ico exporter."""

from __future__ import annotations

from pathlib import Path
import struct

from PyQt6.QtCore import QBuffer, QIODevice, Qt
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap


def render_app_pixmap(size: int = 64) -> QPixmap:
    """Render the Live Translate icon cleanly at any square resolution."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)

    s = size / 64.0
    p.setBrush(QColor("#162044"))
    p.drawRoundedRect(round(3 * s), round(3 * s), round(58 * s), round(58 * s), 14 * s, 14 * s)

    # Teal & blue bilingual speech bubbles
    p.setBrush(QColor("#0d9488"))
    p.drawRoundedRect(round(10 * s), round(13 * s), round(28 * s), round(19 * s), 6 * s, 6 * s)

    p.setBrush(QColor("#2563eb"))
    p.drawRoundedRect(round(26 * s), round(32 * s), round(28 * s), round(19 * s), 6 * s, 6 * s)

    p.setPen(QColor("#ffffff"))
    f = QFont("Microsoft YaHei UI", max(6, round(9 * s)), QFont.Weight.Bold)
    p.setFont(f)
    p.drawText(round(10 * s), round(13 * s), round(28 * s), round(19 * s), Qt.AlignmentFlag.AlignCenter, "MY")
    p.drawText(round(26 * s), round(32 * s), round(28 * s), round(19 * s), Qt.AlignmentFlag.AlignCenter, "中")

    p.end()
    return pix


def build_app_icon() -> QIcon:
    """Build multi-resolution QIcon for Qt windows and taskbar."""
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128):
        icon.addPixmap(render_app_pixmap(sz))
    return icon


def save_ico(path: str | Path) -> Path:
    """Write a multi-size PNG-compressed Windows .ico file."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sizes = [16, 32, 48, 64, 256]
    png_frames: list[tuple[int, bytes]] = []

    for sz in sizes:
        pix = render_app_pixmap(sz)
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        pix.save(buf, "PNG")
        png_frames.append((sz, bytes(buf.data())))
        buf.close()

    header = struct.pack("<HHH", 0, 1, len(png_frames))
    offset = 6 + 16 * len(png_frames)
    entries = bytearray()
    blobs = bytearray()

    for sz, data in png_frames:
        dim = 0 if sz >= 256 else sz
        entries.extend(
            struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        )
        blobs.extend(data)
        offset += len(data)

    out_path.write_bytes(header + bytes(entries) + bytes(blobs))
    return out_path
