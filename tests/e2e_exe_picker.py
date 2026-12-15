"""验证打包后的 exe：Alt+X 控件拾取层是否正常弹出、Esc 是否退出。"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication(sys.argv)
from snip.overlay import grab_virtual_desktop  # noqa: E402
from snip.config import CONFIG_PATH  # noqa: E402
import json  # noqa: E402

user32 = ctypes.windll.user32
user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]

cfg = {}
if CONFIG_PATH.exists():
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
hotkey = cfg.get("hotkey_capture", "Alt+C")
ctl_hotkey = cfg.get("hotkey_control", "Alt+X")
print("配置热键:", hotkey, "/ 控件:", ctl_hotkey)

EXE = os.path.join(ROOT, "dist", "SnipLite.exe")


def brightness(img) -> float:
    """采样若干点求平均亮度。"""
    total = 0.0
    n = 0
    w, h = img.width(), img.height()
    for i in range(1, 10):
        for j in range(1, 6):
            c = img.pixelColor(w * i // 10, h * j // 6)
            total += (c.red() + c.green() + c.blue()) / 3
            n += 1
    return total / max(1, n)


def send_combo(mod_vk: int, vk: int) -> None:
    user32.keybd_event(mod_vk, 0, 0, 0)
    user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(vk, 0, 2, 0)
    user32.keybd_event(mod_vk, 0, 2, 0)


subprocess.run(["C:\\Windows\\System32\\taskkill.exe", "/F", "/T", "/IM", "SnipLite.exe"],
               capture_output=True)
time.sleep(0.5)

proc = subprocess.Popen([EXE])
print("exe 已启动 pid=", proc.pid)
time.sleep(7)

before, _, _ = grab_virtual_desktop()
b0 = brightness(before)
before.save(os.path.join(ROOT, "tests", "out_exe_before.png"))

# Alt+X 触发控件拾取
send_combo(0x12, ord(ctl_hotkey.split("+")[-1]))
time.sleep(2.0)
after, _, _ = grab_virtual_desktop()
b1 = brightness(after)
after.save(os.path.join(ROOT, "tests", "out_exe_picker.png"))
print(f"亮度 前={b0:.1f} 后={b1:.1f} 变化={b1 - b0:+.1f}")

ok = b1 < b0 - 8
print("拾取层弹出:", "OK" if ok else "FAIL")

# Esc 退出
user32.keybd_event(0x1B, 0, 0, 0)
user32.keybd_event(0x1B, 0, 2, 0)
time.sleep(1.5)
back, _, _ = grab_virtual_desktop()
b2 = brightness(back)
print(f"Esc 之后亮度={b2:.1f} 恢复={b2 < b0 + 6}")
print("Esc 退出:", "OK" if b2 < b0 + 6 else "FAIL")

alive = proc.poll() is None
print("exe 仍在运行:", "OK" if alive else "FAIL")

subprocess.run(["C:\\Windows\\System32\\taskkill.exe", "/F", "/T", "/IM", "SnipLite.exe"],
               capture_output=True)
print("DONE")