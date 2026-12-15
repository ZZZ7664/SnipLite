"""最小验证：进控件模式 → 移动 → 左键单击选中。"""
from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)

from snip.config import Config  # noqa: E402
from snip.overlay import CaptureOverlay, grab_virtual_desktop  # noqa: E402

user32 = ctypes.windll.user32
W = user32.GetSystemMetrics(0)
H = user32.GetSystemMetrics(1)


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long), ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("mi", MOUSEINPUT)]


def send(flags: int, x: int = 0, y: int = 0) -> None:
    inp = INPUT(type=0)
    inp.mi.dx = int(x * 65535 / (W - 1))
    inp.mi.dy = int(y * 65535 / (H - 1))
    inp.mi.dwFlags = flags
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


cfg = Config()
base, rect, dpr = grab_virtual_desktop()
ov = CaptureOverlay(base, rect, cfg, dpr)
ov.show()
ov.activateWindow()
TX, TY = 300, 300


def s1():
    ov.toggle_control_mode()
    print("进入控件模式")


def s2():
    send(0x0001 | 0x8000 | 0x4000, TX, TY)


def s3():
    co = ov._ctrl_overlay
    print("识别:", co._info.control_type, co._info.name[:12], co._rect_logical().getRect())
    print("窗口:", co.width(), co.height(), "dark null=", co._dark_pm.isNull(),
          co._dark_pm.size(), "alpha=", co._dark_pm.toImage().pixelColor(60, 600).alpha())
    print("工具条可见:", ov.bar.isVisible(), "overlay 可见:", ov.isVisible())
    co.grab().save(os.path.join(ROOT, "tests", "out_co_grab.png"))
    img, _, _ = grab_virtual_desktop()
    img.save(os.path.join(ROOT, "tests", "out_co_screen.png"))
    print("屏幕(60,600)=", img.pixelColor(60, 600).getRgb())


def s4():
    send(0x0002)
    send(0x0004)
    print("已发左键")


def s5():
    print(f"结果: overlay 可见={ov.isVisible()} 控件层={ov._ctrl_overlay is not None} "
          f"状态={ov._state} 选区={ov._sel.getRect()} 工具条={ov.bar.isVisible()}")


def s6():
    app.quit()


for i, fn in enumerate([s1, s2, s3, s4, s5, s6]):
    QTimer.singleShot(500 + i * 600, fn)
QTimer.singleShot(9000, app.quit)
app.exec()