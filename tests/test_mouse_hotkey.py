"""鼠标侧键热键：钩子能收到 XBUTTON1/2，配置名能正确识别。"""
from __future__ import annotations

import ctypes
import os
import sys
import time
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from snip.winutil import (  # noqa: E402
    MouseButtonHotkeys,
    hotkey_label,
    mouse_hotkey_name,
)

# ---- 名字解析 ----
checks = [
    ("XButton1 识别", mouse_hotkey_name("XButton1") == "xbutton1"),
    ("xbutton2 识别", mouse_hotkey_name("xbutton2") == "xbutton2"),
    ("Mouse5 别名", mouse_hotkey_name("Mouse5") == "xbutton2"),
    ("普通键不误判", mouse_hotkey_name("Alt+X") is None),
    ("中文标签", hotkey_label("XButton1") == "鼠标侧键1"),
    ("普通键原样", hotkey_label("Alt+X") == "Alt+X"),
]

app = QApplication(sys.argv)

# ---- 钩子收事件 ----
got: list[str] = []
hk = MouseButtonHotkeys({"xbutton1", "xbutton2"})
hk.triggered.connect(lambda n: got.append(n))
hk.start()
QTest.qWait(400)

INPUT_MOUSE = 0
MOUSEEVENTF_XDOWN = 0x0080
MOUSEEVENTF_XUP = 0x0100


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT)]

    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def send_x(button: int, down: bool) -> None:
    inp = INPUT(type=INPUT_MOUSE)
    inp.mi = MOUSEINPUT(0, 0, button, MOUSEEVENTF_XDOWN if down else MOUSEEVENTF_XUP, 0, 0)
    ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


for btn, name in ((1, "xbutton1"), (2, "xbutton2")):
    send_x(btn, True)
    time.sleep(0.05)
    send_x(btn, False)
    QTest.qWait(250)

print("钩子收到：", got)
checks.append(("侧键1 触发", "xbutton1" in got))
checks.append(("侧键2 触发", "xbutton2" in got))
hk.stop()

ok = True
for name, val in checks:
    ok = ok and bool(val)
    print(f"{'PASS' if val else 'FAIL'}  {name}")
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)