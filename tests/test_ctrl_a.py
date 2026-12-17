"""验证控件模式下 Ctrl+A：发出 select_all，遮罩回到选区模式并选中整屏。"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPixmap  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from snip.config import Config  # noqa: E402
from snip.control_overlay import ControlOverlay  # noqa: E402
from snip.overlay import CaptureOverlay  # noqa: E402

app = QApplication(sys.argv)
cfg = Config()

img = QImage(900, 600, QImage.Format.Format_RGB32)
img.fill(QColor("#2f2f2f"))
pm = QPixmap.fromImage(img)

co = ControlOverlay(pm, pm, QRect(0, 0, 900, 600), 1.0)
fired = []
co.select_all.connect(lambda: fired.append("select_all"))
co.dismissed.connect(lambda: fired.append("dismissed"))
co.canceled.connect(lambda: fired.append("canceled"))
co._on_key(0x41, True)  # Ctrl+A
QTest.qWait(30)
print("控件层 Ctrl+A 触发：", fired, "done =", co._done)

ov = CaptureOverlay(img, QRect(0, 0, 900, 600), cfg, 1.0)
ov.show()
QTest.qWait(150)
ov._ctrl_mode = True
ov._sel = QRect(10, 10, 50, 50)
ov._on_ctrl_select_all()
QTest.qWait(60)
print("遮罩状态：", ov._state, "ctrl_mode =", ov._ctrl_mode, "sel =", ov._sel.getRect())

ok = fired == ["select_all"] and ov._state == "ready" and ov._ctrl_mode is False
ok = ok and ov._sel == QRect(0, 0, ov.width(), ov.height())
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)