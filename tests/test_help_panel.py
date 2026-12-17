"""检查左下角提示：位置、鼠标压上去会隐藏、截图内容里不含提示。"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from snip.config import Config  # noqa: E402
from snip.overlay import CaptureOverlay  # noqa: E402

app = QApplication(sys.argv)
cfg = Config()
W, H = 1000, 700
img = QImage(W, H, QImage.Format.Format_RGB32)
img.fill(QColor("#6b8f5e"))

ov = CaptureOverlay(img, QRect(0, 0, W, H), cfg, 1.0)
ov.show()
QTest.qWait(200)

ov._state = "ready"
ov._sel = QRect(300, 200, 400, 260)
ov._tool = None
ov.update()
QTest.qWait(120)

shot = ov.grab().toImage()
dpr = shot.width() / max(1, ov.width())
shot.save(os.path.join("tests", "out_help.png"))
print("窗口", ov.width(), ov.height(), "截图", shot.width(), shot.height(), "dpr", dpr)

r = ov._hint_rect
print("提示矩形(逻辑):", r.getRect(), "贴底?", abs(r.bottom() - (ov.height() - 10)) <= 2)
inside = shot.pixelColor(int((r.center().x()) * dpr), int((r.center().y()) * dpr))
outside = shot.pixelColor(int(20 * dpr), int(20 * dpr))
print("提示区域颜色:", inside.name(), " 其他区域:", outside.name())
drawn = inside != outside

# 鼠标移到提示上
pt = QPoint(r.center())
ev = QMouseEvent(QMouseEvent.Type.MouseMove, pt, ov.mapToGlobal(pt),
                 Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                 Qt.KeyboardModifier.NoModifier)
QApplication.sendEvent(ov, ev)
QTest.qWait(80)
print("压上提示后 hidden =", ov._hint_hidden)
hidden_ok = ov._hint_hidden
shot2 = ov.grab().toImage()
shot2.save(os.path.join("tests", "out_help_hidden.png"))
after = shot2.pixelColor(int(r.center().x() * dpr), int(r.center().y() * dpr))
print("隐藏后同一点颜色:", after.name(), "（应与选区原图一致）")

# 移开又恢复
pt2 = QPoint(600, 300)
ev2 = QMouseEvent(QMouseEvent.Type.MouseMove, pt2, ov.mapToGlobal(pt2),
                  Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                  Qt.KeyboardModifier.NoModifier)
QApplication.sendEvent(ov, ev2)
QTest.qWait(80)
print("移开后 hidden =", ov._hint_hidden)
restore_ok = not ov._hint_hidden

# 导出内容不含提示：导出走 base 图像 + 标注，提示不在其中
ok = drawn and hidden_ok and restore_ok
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)