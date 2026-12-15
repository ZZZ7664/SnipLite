"""生成多尺寸 Windows .ico（内嵌 PNG 帧），供 PyInstaller 打包使用。"""
import os
import struct
import sys

sys.path.insert(0, r"C:\Users\ZZZ7664\Doubao\chats\2026-12-15\new-chat-1\SnipLite")

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)


def render(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#e8443a"))
    r = max(1.0, size * 0.06)
    p.drawRoundedRect(QRectF(r, r, size - 2 * r, size - 2 * r), size * 0.24, size * 0.24)

    pen = QPen(QColor("#ffffff"), max(1.6, size * 0.055))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    m = size * 0.27
    w = size - 2 * m
    p.drawRect(QRectF(m, m, w, w))

    p.setPen(QPen(QColor("#ffffff"), max(1.0, size * 0.038)))
    a = size * 0.115
    for (cx, cy, dx, dy) in ((m, m, 1, 1), (m + w, m, -1, 1),
                             (m, m + w, 1, -1), (m + w, m + w, -1, -1)):
        p.drawLine(cx, cy, cx + dx * a, cy)
        p.drawLine(cx, cy, cx, cy + dy * a)
    p.end()
    return img


def png_bytes(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(ba)


sizes = [256, 128, 64, 48, 32, 16]
frames = [(s, png_bytes(render(s))) for s in sizes]

out = os.path.join(r"C:\Users\ZZZ7664\Doubao\chats\2026-12-15\new-chat-1\SnipLite", "SnipLite.ico")
header = struct.pack("<HHH", 0, 1, len(frames))
entries = b""
offset = 6 + 16 * len(frames)
data = b""
for s, png in frames:
    dim = 0 if s >= 256 else s
    entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
    offset += len(png)
    data += png
with open(out, "wb") as f:
    f.write(header + entries + data)
print("written", out, os.path.getsize(out), "bytes")