"""控件拾取真实端到端验证（SendInput 产生真实输入事件）。

会短暂移动鼠标并发送一次 Ctrl+C（被钩子吞掉，不会影响其他程序），
结束后恢复鼠标位置。
"""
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

from snip.control_picker import ControlPicker  # noqa: E402
from snip.overlay import grab_virtual_desktop  # noqa: E402

user32 = ctypes.windll.user32

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long), ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("mi", MOUSEINPUT)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT

W = user32.GetSystemMetrics(0)
H = user32.GetSystemMetrics(1)

origin = wintypes.POINT()
user32.GetCursorPos(ctypes.byref(origin))


def warp(x: int, y: int) -> None:
    """绝对坐标移动鼠标（真实输入，会经过低级钩子）。"""
    ax = int(x * 65535 / (W - 1))
    ay = int(y * 65535 / (H - 1))
    inp = INPUT(type=INPUT_MOUSE)
    inp.mi.dx = ax
    inp.mi.dy = ay
    inp.mi.dwFlags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004


def click_left() -> None:
    inp = INPUT(type=INPUT_MOUSE)
    inp.mi.dwFlags = MOUSEEVENTF_LEFTDOWN
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
    inp2 = INPUT(type=INPUT_MOUSE)
    inp2.mi.dwFlags = MOUSEEVENTF_LEFTUP
    user32.SendInput(1, ctypes.byref(inp2), ctypes.sizeof(INPUT))


def tap_ctrl_c() -> None:
    user32.keybd_event(0x11, 0, 0, 0)
    user32.keybd_event(ord("C"), 0, 0, 0)
    user32.keybd_event(ord("C"), 0, 2, 0)
    user32.keybd_event(0x11, 0, 2, 0)


state = {"action": None, "payload": None, "moves": 0}
picker = ControlPicker()


def on_finished(action, payload):
    state["action"] = action
    state["payload"] = payload


picker.finished.connect(on_finished)
picker._hooks_move = None
picker.start()

_orig_move = picker._on_move


def counting_move(x, y):
    state["moves"] += 1
    _orig_move(x, y)


picker._on_move = counting_move
picker._hooks.mouse_moved.disconnect()
picker._hooks.mouse_moved.connect(picker._on_move)

print(f"拾取层启动 {W}x{H}")


def step_move():
    if len(sys.argv) >= 3:
        warp(int(sys.argv[1]), int(sys.argv[2]))
    else:
        warp(int(W * 0.18), H - 40)


def step_dump():
    img, rect, dpr = grab_virtual_deskimg()
    out = os.path.join(ROOT, "tests", "out_picker_live.png")
    img.save(out)
    info = picker._info
    print(f"钩子移动事件 {state['moves']} 次")
    print(f"高亮控件: {info.control_type} class={info.class_name!r} rect={info.rect}")
    print(f"文本来源={info.text_source!r} 文本长度={len(info.text)} 链长={len(picker._chain)}")
    print(f"截图 {out}")


def grab_virtual_deskimg():
    return grab_virtual_desktop()


MODE = sys.argv[3] if len(sys.argv) >= 4 else "text"


def step_copy():
    if MODE == "shot":
        click_left()
    else:
        tap_ctrl_c()


def step_done():
    print("action =", state["action"])
    payload = state["payload"]
    if isinstance(payload, tuple) and isinstance(payload[0], str):
        text = payload[0]
        print(f"文字 {len(text)} 字符: {text[:70]!r}")
        print("TEXT_OK" if text.strip() else "TEXT_EMPTY")
    elif isinstance(payload, tuple):
        img = payload[0]
        info = payload[1]
        out = os.path.join(ROOT, "tests", "out_ctrl_shot.png")
        img.save(out)
        print("payload 图像:", img.width(), img.height(),
              "控件:", info.control_type, info.name, "->", out)
    user32.SetCursorPos(origin.x, origin.y)
    app.quit()


QTimer.singleShot(500, step_move)
QTimer.singleShot(1500, step_move)
QTimer.singleShot(1900, step_dump)
QTimer.singleShot(2400, step_copy)
QTimer.singleShot(3400, step_done)
QTimer.singleShot(10000, app.quit)

app.exec()
print("DONE")