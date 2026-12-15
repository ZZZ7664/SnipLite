"""生成演示截图：截一张带标注的界面图，用于展示效果。"""
import ctypes
import os
import subprocess
import sys
import time

ROOT = r"C:\Users\ZZZ7664\Doubao\chats\2026-12-15\new-chat-1\SnipLite"
PY = r"C:\Users\ZZZ7664\AppData\Local\Programs\Python\Python313\python.exe"
sys.path.insert(0, ROOT)

u = ctypes.windll.user32
VK_F1, VK_ESC = 0x70, 0x1B
LD, LU = 0x0002, 0x0004


def load_capture_hotkey() -> str:
    import json
    from pathlib import Path
    p = Path(os.environ.get("APPDATA", "")) / "SnipLite" / "config.json"
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("hotkey_capture", "F1")
    except Exception:
        return "F1"


def send_combo(combo: str) -> None:
    from snip.winutil import MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, parse_hotkey
    mods, vk = parse_hotkey(combo)
    keys = []
    if mods & MOD_ALT:
        keys.append(0x12)
    if mods & MOD_CONTROL:
        keys.append(0x11)
    if mods & MOD_SHIFT:
        keys.append(0x10)
    if mods & MOD_WIN:
        keys.append(0x5B)
    for k in keys:
        u.keybd_event(k, 0, 0, 0)
        time.sleep(0.03)
    u.keybd_event(vk, 0, 0, 0)
    time.sleep(0.06)
    u.keybd_event(vk, 0, 2, 0)
    time.sleep(0.03)
    for k in reversed(keys):
        u.keybd_event(k, 0, 2, 0)
        time.sleep(0.03)


def press(vk):
    u.keybd_event(vk, 0, 0, 0)
    time.sleep(0.05)
    u.keybd_event(vk, 0, 2, 0)


def move(x, y):
    u.SetCursorPos(int(x), int(y))
    time.sleep(0.03)


def drag(x1, y1, x2, y2, steps=8):
    move(x1, y1)
    time.sleep(0.08)
    u.mouse_event(LD, 0, 0, 0, 0)
    time.sleep(0.1)
    for i in range(1, steps + 1):
        move(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps)
    time.sleep(0.12)
    u.mouse_event(LU, 0, 0, 0, 0)
    time.sleep(0.35)


def click(x, y):
    move(x, y)
    time.sleep(0.05)
    u.mouse_event(LD, 0, 0, 0, 0)
    time.sleep(0.06)
    u.mouse_event(LU, 0, 0, 0, 0)
    time.sleep(0.3)


def main():
    capture_key = load_capture_hotkey()
    print("使用截图热键:", capture_key)
    proc = subprocess.Popen([PY, "main.py"], cwd=ROOT,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    time.sleep(4)

    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv)

    send_combo(capture_key)
    time.sleep(1.5)
    drag(600, 300, 1900, 1100)

    # 矩形工具画框
    press(0x52)
    time.sleep(0.25)
    drag(700, 420, 1400, 800, steps=5)

    # 箭头
    press(0x41)
    time.sleep(0.25)
    drag(1500, 500, 1750, 350, steps=5)

    # 序号
    press(0x4E)
    time.sleep(0.25)
    click(760, 470)
    click(1520, 460)

    # 马赛克
    press(0x4D)
    time.sleep(0.25)
    drag(1180, 900, 1500, 1010, steps=4)

    # 文字工具点到别处（避免进入输入态）
    time.sleep(0.3)
    move(900, 950)
    time.sleep(0.6)

    shot = os.path.join(ROOT, "docs")
    os.makedirs(shot, exist_ok=True)
    pm = app.primaryScreen().grabWindow(0)
    path = os.path.join(shot, "演示.png")
    pm.save(path, "PNG")
    print("saved", path, pm.width(), pm.height())

    press(VK_ESC)
    time.sleep(0.8)
    press(VK_ESC)
    time.sleep(0.5)
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()


if __name__ == "__main__":
    main()