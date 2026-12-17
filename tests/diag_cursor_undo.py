"""诊断：选区手柄光标形状 / 序号撤销计数。"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from snip.config import Config  # noqa: E402
from snip.overlay import CaptureOverlay  # noqa: E402
from snip.shapes import NumberShape  # noqa: E402

app = QApplication(sys.argv)
cfg = Config()
img = QImage(1000, 700, QImage.Format.Format_RGB32)
img.fill(QColor("#333333"))

ov = CaptureOverlay(img, QRect(0, 0, 1000, 700), cfg, 1.0)
ov.show()
QTest.qWait(200)

ov._state = "ready"
ov._sel = QRect(100, 100, 401, 301)
ov._tool = None
ov._resize_mode = None

rows = []
cases = [
    ("左上 tl", QPoint(100, 100), Qt.CursorShape.SizeFDiagCursor),
    ("右下 br", QPoint(500, 400), Qt.CursorShape.SizeFDiagCursor),
    ("右上 tr", QPoint(500, 100), Qt.CursorShape.SizeBDiagCursor),
    ("左下 bl", QPoint(100, 400), Qt.CursorShape.SizeBDiagCursor),
    ("上边 tm", QPoint(300, 100), Qt.CursorShape.SizeVerCursor),
    ("下边 bm", QPoint(300, 400), Qt.CursorShape.SizeVerCursor),
    ("左边 ml", QPoint(100, 250), Qt.CursorShape.SizeHorCursor),
    ("右边 mr", QPoint(500, 250), Qt.CursorShape.SizeHorCursor),
    ("选区内", QPoint(300, 250), Qt.CursorShape.SizeAllCursor),
    ("选区外", QPoint(900, 600), Qt.CursorShape.CrossCursor),
]
print("== 直接调用 _update_cursor ==")
for name, pt, exp in cases:
    ov._update_cursor(pt)
    got = ov.cursor().shape()
    print(f"{'OK ' if got == exp else 'BAD'} {name}: got={got} exp={exp}")
    rows.append(got == exp)

print("== 通过 mouseMoveEvent 事件（直接投递 QMouseEvent） ==")
from PySide6.QtGui import QMouseEvent  # noqa: E402


def send_move(pt):
    ev = QMouseEvent(QMouseEvent.Type.MouseMove, pt, ov.mapToGlobal(pt),
                     Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                     Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(ov, ev)


for name, pt, exp in cases:
    ov.setCursor(Qt.CursorShape.ArrowCursor)
    send_move(pt)
    QTest.qWait(5)
    got = ov.cursor().shape()
    print(f"{'OK ' if got == exp else 'BAD'} {name}: got={got} exp={exp}")

print("== 拖拽过程中光标 ==")
for handle, pt in (("tl", QPoint(100, 100)), ("bm", QPoint(300, 400))):
    ov._state = "ready"
    ov._sel = QRect(100, 100, 401, 301)
    ov._resize_mode = handle
    ov._drag_origin = pt
    ov._sel_origin = QRect(ov._sel)
    ov.setCursor(Qt.CursorShape.ArrowCursor)
    send_move(QPoint(pt.x() + 5, pt.y() + 5))
    QTest.qWait(5)
    print(f"拖拽 {handle}: cursor={ov.cursor().shape()} 期望={ov._HANDLE_CURSORS[handle]}")
ov._resize_mode = None
ov._sel = QRect(100, 100, 401, 301)

print("== 序号撤销 ==")
ov._tool = "number"
ov._number_counter = 0
ov._shapes.clear()
ov._redo.clear()
ov._begin_shape(QPoint(200, 200))
ov._begin_shape(QPoint(220, 220))
print("标两个后：", [s.number for s in ov._shapes if isinstance(s, NumberShape)],
      "counter=", ov._number_counter)
ov._undo_last()
print("撤销后 counter=", ov._number_counter, "shapes=", len(ov._shapes))
ov._begin_shape(QPoint(240, 240))
nums = [s.number for s in ov._shapes if isinstance(s, NumberShape)]
print("重标后：", nums, "counter=", ov._number_counter)
print("== 结果 ==", "PASS" if nums == [1, 2] else "FAIL(序号没回退)")