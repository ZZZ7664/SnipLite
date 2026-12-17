"""测控件详情面板的响应速度：面板本身要立刻出来，重查询分批补。"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import ctypes  # noqa: E402
from ctypes import wintypes  # noqa: E402

from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from snip import uia  # noqa: E402
from snip.control_info import ControlInfoPanel  # noqa: E402

app = QApplication(sys.argv)

pt = wintypes.POINT()
ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
x, y = pt.x, pt.y
print(f"取样点: {x},{y}")

t = time.perf_counter()
c = uia.control_at(x, y)
t_ctrl = (time.perf_counter() - t) * 1000
if c is None:
    print("没取到控件，请把鼠标移到有控件的窗口上再跑")
    sys.exit(1)

t = time.perf_counter()
info = uia.describe(c)
t_desc = (time.perf_counter() - t) * 1000

t = time.perf_counter()
panel = ControlInfoPanel(c, info, region_img=None)
t_panel = (time.perf_counter() - t) * 1000

print(f"控件={info.control_type} name={info.name!r} text={info.text[:20]!r}")
print(f"control_at {t_ctrl:.0f}ms | describe {t_desc:.0f}ms | 面板构造 {t_panel:.0f}ms")

panel.show_near(QPoint(x, y), QPoint(x, y))
QTest.qWait(1200)
for key in ("进程", "可用模式", "父链"):
    print(f"  {key}: {panel._vals[key].text()[:60]}")
print("分批补全完成" if all(panel._vals[k].text() != "读取中…"
                            for k in ("进程", "可用模式", "父链")) else "仍有字段未补全")
panel.close()