"""打包后的 exe 全链路：Alt+C 截图 → Tab 控件识别 → 高亮 → Esc 退出。"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import time

from PySide6.QtWidgets import QApplication

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

app = QApplication(sys.argv)
from snip.overlay import grab_virtual_desktop  # noqa: E402

user32 = ctypes.windll.user32
EXE = os.path.join(ROOT, "dist", "SnipLite.exe")
cfg_path = os.path.join(os.environ["APPDATA"], "SnipLite", "config.json")
cap = "Alt+C"
if os.path.exists(cfg_path):
    try:
        cap = json.load(open(cfg_path, encoding="utf-8")).get("hotkey_capture", cap)
    except Exception:
        pass
print("截图热键:", cap)

W = user32.GetSystemMetrics(0)
H = user32.GetSystemMetrics(1)


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("mi", MOUSEINPUT)]


def warp(x, y):
    inp = INPUT(type=0)
    inp.mi.dx = int(x * 65535 / (W - 1))
    inp.mi.dy = int(y * 65535 / (H - 1))
    inp.mi.dwFlags = 0x0001 | 0x8000 | 0x4000
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def hotkey():
    mods = []
    for part in cap.split("+"):
        p = part.strip().lower()
        if p in ("alt",):
            mods.append(0x12)
        elif p in ("ctrl", "control"):
            mods.append(0x11)
        elif p in ("shift",):
            mods.append(0x10)
        elif p in ("win",):
            mods.append(0x5B)
        else:
            key = ord(p.upper()) if len(p) == 1 else {"f1": 0x70, "f2": 0x71, "f3": 0x72,
                                                     "f4": 0x73}.get(p, 0)
    for m in mods:
        user32.keybd_event(m, 0, 0, 0)
    user32.keybd_event(key, 0, 0, 0)
    user32.keybd_event(key, 0, 2, 0)
    for m in reversed(mods):
        user32.keybd_event(m, 0, 2, 0)


def tap(vk):
    user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(vk, 0, 2, 0)


def shot(name):
    img, _, _ = grab_virtual_desktop()
    path = os.path.join(ROOT, "tests", name)
    img.save(path)
    return img, path


proc = subprocess.Popen([EXE])
print("启动 exe pid=", proc.pid)
time.sleep(4.5)

warp(300, 300)
time.sleep(0.3)
hotkey()
time.sleep(1.3)
img1, p1 = shot("out_exe_shot.png")
print("截图态 (60,600)=", img1.pixelColor(60, 600).getRgb()[:3])

tap(0x09)
time.sleep(1.2)
warp(300, 300)
time.sleep(1.0)
img2, p2 = shot("out_exe_ctrl.png")
print("控件态 (60,600)=", img2.pixelColor(60, 600).getRgb()[:3], p2)

tap(0x1B)
time.sleep(0.4)
tap(0x1B)
time.sleep(0.6)
img3, _ = shot("out_exe_after.png")
print("退出后 (60,600)=", img3.pixelColor(60, 600).getRgb()[:3])

alive = proc.poll() is None
print("exe 仍在运行:", alive)
subprocess.run(["C:\\Windows\\System32\\taskkill.exe", "/F", "/T", "/PID", str(proc.pid)],
               capture_output=True)
print("DONE")