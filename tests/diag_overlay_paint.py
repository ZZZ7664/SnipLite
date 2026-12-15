"""诊断：透明置顶窗口上绘制半透明遮罩，点透前后是否有差异。"""
from __future__ import annotations

import ctypes
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication(sys.argv)

from snip.overlay import grab_virtual_desktop  # noqa: E402
from snip.control_picker import make_click_through  # noqa: E402

geo = QRect()
for s in QGuiApplication.screens():
    geo = s.geometry() if geo.isNull() else geo.united(s.geometry())

CLICK_THROUGH = "--ct" in sys.argv


class W(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setGeometry(geo)

    def paintEvent(self, e):
        p = QPainter(self)
        size = self.size()
        layer = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(QColor(0, 0, 0, 120))
        p.drawImage(0, 0, layer)
        # 参考块：纯色，用于确认绘制确实生效
        p.fillRect(40, 40, 200, 100, QColor(232, 68, 58, 255))
        p.fillRect(40, 160, 200, 100, QColor(0, 200, 120, 128))
        p.end()


w = W()
w.show()
w.raise_()
if CLICK_THROUGH:
    ok = make_click_through(int(w.winId()))
    print("make_click_through:", ok)


def shot():
    img, rect, dpr = grab_virtual_desktop()
    name = "out_diag_ct.png" if CLICK_THROUGH else "out_diag_plain.png"
    out = os.path.join(ROOT, "tests", name)
    img.save(out)
    # 取一个纯白区域附近的像素判断是否变暗
    px = img.pixelColor(1600, 300)
    print(f"click_through={CLICK_THROUGH} 采样像素={px.name()} "
          f"alpha={px.alpha()} -> {out}")
    w.close()
    app.quit()


QTimer.singleShot(700, shot)
QTimer.singleShot(5000, app.quit)
app.exec()
print("DONE")