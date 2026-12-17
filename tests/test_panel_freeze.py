"""验证详情面板打开后：高亮控件被冻结；点面板内部不关面板，点外部才关。"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPixmap  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from snip import uia  # noqa: E402
from snip.control_overlay import ControlOverlay  # noqa: E402

app = QApplication(sys.argv)
result = []

img = QImage(400, 300, QImage.Format.Format_RGB32)
img.fill(QColor("#303030"))
pm = QPixmap.fromImage(img)

co = ControlOverlay(pm, pm, QRect(0, 0, 1100, 800), 1.0)
co.show()
QTest.qWait(150)

info = uia.ControlInfo(control_type="GroupControl", type_cn="分组",
                       name="doc_editor", rect=(50, 60, 350, 260))
co._chain = [None]
co._info = info
co._show_info(200, 150)
QTest.qWait(200)

result.append(("面板已打开", co._panel is not None))
result.append(("打开面板后冻结", co._frozen is True))

before = co._info
co._on_move(600, 500)
QTest.qWait(60)
result.append(("移动鼠标不换控件", co._info is before))

co._on_wheel(-120)
QTest.qWait(30)
result.append(("滚轮也不换控件", co._info is before))

panel = co._panel
geo = panel.frameGeometry()
inside = QPoint(geo.center().x(), geo.center().y())
result.append(("面板内部坐标判定", co._in_panel(inside.x(), inside.y())))
result.append(("面板外部坐标判定", not co._in_panel(20, 20)))

co._on_left(inside.x(), inside.y())
QTest.qWait(80)
result.append(("点面板内部不关面板", co._panel is panel))

co._on_left(20, 20)
QTest.qWait(120)
result.append(("点面板外部关闭面板", co._panel is None))
result.append(("关闭后解冻", co._frozen is False))

ok = True
for name, val in result:
    ok = ok and bool(val)
    print(f"{'PASS' if val else 'FAIL'}  {name}")
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)