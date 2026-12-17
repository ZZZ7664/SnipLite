"""验证截图界面里的控件模式：Tab 切换 / 高亮 / Ctrl+C / 右键详情 / 单击选中。"""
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
origin = wintypes.POINT()
user32.GetCursorPos(ctypes.byref(origin))

TX = int(sys.argv[1]) if len(sys.argv) > 1 else int(W * 0.18)
TY = int(sys.argv[2]) if len(sys.argv) > 2 else 300


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long), ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("mi", MOUSEINPUT)]


def warp(x: int, y: int) -> None:
    inp = INPUT(type=0)
    inp.mi.dx = int(x * 65535 / (W - 1))
    inp.mi.dy = int(y * 65535 / (H - 1))
    inp.mi.dwFlags = 0x0001 | 0x8000 | 0x4000
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def click(flag_down: int, flag_up: int) -> None:
    for flag in (flag_down, flag_up):
        inp = INPUT(type=0)
        inp.mi.dwFlags = flag
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def tap(vk: int, ctrl: bool = False) -> None:
    if ctrl:
        user32.keybd_event(0x11, 0, 0, 0)
    user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(vk, 0, 2, 0)
    if ctrl:
        user32.keybd_event(0x11, 0, 2, 0)


cfg = Config()
base, rect, dpr = grab_virtual_desktop()
ov = CaptureOverlay(base, rect, cfg, dpr)
ov.show()
ov.activateWindow()


def bogus(tag):
    print("FAIL", tag)


def step_enter():
    ov.toggle_control_mode()
    co = ov._ctrl_overlay
    print(f"[进入] overlay 可见={ov.isVisible()} 控件层={co is not None} "
          f"控件层可见={co.isVisible() if co else None}")


def step_move():
    warp(TX, TY)


def step_check():
    co = ov._ctrl_overlay
    info = co._info
    print(f"[识别] {info.control_type} name={info.name[:16]!r} "
          f"rect={info.rect} 文本={len(info.text)} 链={len(co._chain)}")
    img, _, _ = grab_virtual_desktop()
    img.save(os.path.join(ROOT, "tests", "out_ctrl_mode.png"))


def step_copy():
    tap(0x43, ctrl=True)


def step_clip():
    txt = QApplication.clipboard().text()
    co = ov._ctrl_overlay
    print(f"[复制] {len(txt)} 字符 {txt[:30]!r} 提示={co._hint[:30]!r}")


def step_right():
    click(0x0008, 0x0010)


def step_panel():
    co = ov._ctrl_overlay
    print("[详情] 面板:", "显示" if co._panel is not None else "无")
    img, _, _ = grab_virtual_desktop()
    img.save(os.path.join(ROOT, "tests", "out_ctrl_info.png"))
    if co._panel is not None:
        co._panel.close()


def step_left():
    co = ov._ctrl_overlay
    co._hooks.left_down.connect(lambda x, y: print(f"[钩子左键] {x},{y}"))
    co.picked.connect(lambda r: print(f"[picked] {r.getRect()}"))
    print(f"[左键前] panel={co._panel} done={co._done} "
          f"rect={co._rect_logical().getRect()} "
          f"eat={co._hooks.eat_clicks if co._hooks else None}")
    click(0x0002, 0x0004)


def step_after_pick():
    print(f"[选中后] overlay 可见={ov.isVisible()} 控件层={ov._ctrl_overlay} "
          f"状态={ov._state} 选区={ov._sel.getRect()} 工具条={ov.bar.isVisible()}")


def step_enter_again():
    ov.toggle_control_mode()
    print(f"[再次进入] 控件层={ov._ctrl_overlay is not None} overlay 可见={ov.isVisible()}")


def step_tab():
    tap(0x09)


def step_after_tab():
    print(f"[Tab 返回] overlay 可见={ov.isVisible()} 控件层={ov._ctrl_overlay} "
          f"状态={ov._state}")


def step_esc_exit():
    user32.SetCursorPos(origin.x, origin.y)
    tap(0x1B)


def step_done():
    print("DONE")
    app.quit()


QTimer.singleShot(400, step_enter)
QTimer.singleShot(700, step_move)
QTimer.singleShot(1400, step_check)
QTimer.singleShot(1700, step_copy)
QTimer.singleShot(2000, step_clip)
QTimer.singleShot(2200, step_right)
QTimer.singleShot(2800, step_panel)
QTimer.singleShot(4000, step_left)
QTimer.singleShot(4700, step_after_pick)
QTimer.singleShot(5000, step_enter_again)
QTimer.singleShot(5600, step_tab)
QTimer.singleShot(6200, step_after_tab)
QTimer.singleShot(6600, step_esc_exit)
QTimer.singleShot(7400, step_done)
QTimer.singleShot(12000, app.quit)

app.exec()
