"""离屏渲染设置对话框的数字框，检查按钮是否完整、点击区是否覆盖整块。"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)

from snip.app import SettingsDialog  # noqa: E402
from snip.config import Config  # noqa: E402

cfg = Config()
dlg = SettingsDialog(cfg)
dlg.adjustSize()
dlg.resize(dlg.sizeHint())
dlg.show()
dlg.move(60, 60)
dlg.raise_()
dlg.activateWindow()
QTest.qWait(400)

img = dlg.grab().toImage()
out = os.path.join(ROOT, "tests", "out_settings.png")
img.save(out)

# 逐像素探测：在 spinbox 右上角 18x14 区域内，哪些点属于按钮
sp = dlg.sp_block
geo = sp.geometry()
print("spinbox 尺寸:", sp.width(), sp.height(), "位置:", geo.x(), geo.y())
for name, widget in (("马赛克", dlg.sp_block), ("描边", dlg.sp_width), ("字号", dlg.sp_font)):
    w, h = widget.width(), widget.height()
    print(f"{name}: {w}x{h}  按钮区应占右侧 18px，编辑区 {int(w - 26)}px")

# 用 childAt 判断按钮是否被输入框覆盖：spinbox 有 lineEdit 子控件
le = sp.lineEdit()
print("lineEdit 宽度:", le.width(), "spinbox 宽度:", sp.width(),
      "→ 剩余按钮区:", sp.width() - le.width() - 6)
print("保存:", out)

# 悬停到上按钮，检查背景是否变色（交互反馈）
from PySide6.QtTest import QTest  # noqa: E402

sp = dlg.sp_block


def sample(point_in_sp: QPoint) -> tuple:
    """取 spinbox 内某点在对话框截图里的颜色（截图按 dpr 放大过）。"""
    img = dlg.grab().toImage()
    dpr = img.devicePixelRatio() or 1.0
    pos = sp.mapTo(dlg, point_in_sp)
    return img.pixelColor(int(pos.x() * dpr), int(pos.y() * dpr)).getRgb()[:3]


up_center = QPoint(sp.width() - 16, 4)
down_center = QPoint(sp.width() - 16, sp.height() - 5)
before_up = sample(up_center)
before_down = sample(down_center)

# 用真实鼠标移动触发 :hover（QTest.mouseMove 在离屏窗口上不生效）
import ctypes  # noqa: E402
from ctypes import wintypes  # noqa: E402


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("mi", MOUSEINPUT)]


user32 = ctypes.windll.user32
SW, SH = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
origin = wintypes.POINT()
user32.GetCursorPos(ctypes.byref(origin))


def warp(x: int, y: int) -> None:
    inp = INPUT(type=0)
    inp.mi.dx = int(x * 65535 / (SW - 1))
    inp.mi.dy = int(y * 65535 / (SH - 1))
    inp.mi.dwFlags = 0x0001 | 0x8000 | 0x4000
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


dlg.activateWindow()
QTest.qWait(200)
gp = sp.mapToGlobal(up_center)


def screen_px(pt: QPoint) -> tuple:
    """真实屏幕采样，能反映 :hover 伪态。"""
    img = QGuiApplication.primaryScreen().grabWindow(0)
    dpr = img.devicePixelRatio() or 1.0
    return img.toImage().pixelColor(int(pt.x() * dpr), int(pt.y() * dpr)).getRgb()[:3]


before_screen = screen_px(gp)
warp(gp.x(), gp.y())
QTest.qWait(500)
after_screen = screen_px(gp)
print(f"屏幕采样 静止={before_screen} 悬停={after_screen} "
      f"变化={'是' if before_screen != after_screen else '否'}")
dlg.grab().save(os.path.join(ROOT, "tests", "out_settings_hover.png"))
user32.SetCursorPos(origin.x, origin.y)

dlg.close()


