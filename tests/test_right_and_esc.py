"""验证两件事：

1. 截图遮罩上右键：按下不立即关窗（避免抬起穿透到下层的浏览器），抬起才取消。
2. 控件模式下 Esc 发出 canceled（退出整个截图），Tab 仍发出 dismissed（回选区）。
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QPoint, QRect, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPixmap  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from snip.config import Config  # noqa: E402
from snip.overlay import CaptureOverlay  # noqa: E402

app = QApplication(sys.argv)
result = []


def make_img() -> QImage:
    img = QImage(300, 300, QImage.Format.Format_RGB32)
    img.fill(QColor("#202020"))
    return img


def test_right_button() -> None:
    ov = CaptureOverlay(make_img(), QRect(0, 0, 300, 300), Config())
    fired = []
    ov.finished.connect(lambda _img, act: fired.append(act))
    ov.show()
    QTest.qWait(150)

    QTest.mousePress(ov, Qt.MouseButton.RightButton,
                     Qt.KeyboardModifier.NoModifier, QPoint(120, 120))
    QTest.qWait(60)
    still_open = ov.isVisible()
    QTest.mouseRelease(ov, Qt.MouseButton.RightButton,
                       Qt.KeyboardModifier.NoModifier, QPoint(120, 120))
    QTest.qWait(250)
    result.append(("右键按下不立即关窗", still_open))
    result.append(("右键抬起退出截图", fired == ["cancel"]))
    try:
        if ov.isVisible():
            ov.close()
    except RuntimeError:
        pass


def run_ctrl(key: int) -> list:
    from snip.control_overlay import ControlOverlay

    pm = QPixmap.fromImage(make_img())
    co = ControlOverlay(pm, pm, QRect(0, 0, 300, 300), 1.0)
    got: list = []
    co.canceled.connect(lambda: got.append("canceled"))
    co.dismissed.connect(lambda: got.append("dismissed"))
    co.show()
    QTest.qWait(150)
    co._on_key(key, False)
    QTest.qWait(120)
    try:
        if co.isVisible():
            co.close()
    except RuntimeError:
        pass
    return got


test_right_button()

result.append(("控件模式 Esc 退出截图", run_ctrl(0x1B) == ["canceled"]))
result.append(("控件模式 Tab 回选区", run_ctrl(0x09) == ["dismissed"]))

QTimer.singleShot(100, app.quit)
app.exec()

ok = True
for name, val in result:
    ok = ok and bool(val)
    print(f"{'PASS' if val else 'FAIL'}  {name}")
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)