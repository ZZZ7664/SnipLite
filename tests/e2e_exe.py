"""打包产物验证：启动 SnipLite.exe，走一遍截图→复制。"""
import ctypes
import os
import subprocess
import sys
import time

ROOT = r"C:\Users\ZZZ7664\Doubao\chats\2026-12-15\new-chat-1\SnipLite"
EXE = os.path.join(ROOT, "dist", "SnipLite.exe")

u = ctypes.windll.user32
VK_F1, VK_ENTER = 0x70, 0x0D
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
    sys.path.insert(0, ROOT)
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


def main():
    fails = []
    capture_key = load_capture_hotkey()
    print(f"使用截图热键: {capture_key}")
    proc = subprocess.Popen([EXE], cwd=os.path.dirname(EXE))
    print("等待 exe 解包启动...", flush=True)
    time.sleep(14)
    alive = proc.poll() is None
    print("ok   exe 正在运行" if alive else "FAIL exe 已退出")
    if not alive:
        return 1

    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv)  # noqa: F841
    QApplication.clipboard().clear()

    send_combo(capture_key)
    time.sleep(1.6)
    move(500, 500)
    time.sleep(0.1)
    u.mouse_event(LD, 0, 0, 0, 0)
    time.sleep(0.15)
    for i in range(1, 9):
        move(500 + i * 100, 500 + i * 62)
    time.sleep(0.2)
    u.mouse_event(LU, 0, 0, 0, 0)
    time.sleep(0.6)
    press(VK_ENTER)
    time.sleep(1.2)

    img = QApplication.clipboard().image()
    if img.isNull():
        print("FAIL 剪贴板无图像")
        fails.append("clipboard")
    else:
        print(f"ok   截图成功: {img.width()}x{img.height()}")
        if not (750 <= img.width() <= 900 and 460 <= img.height() <= 560):
            print(f"FAIL 尺寸异常 {img.width()}x{img.height()}")
            fails.append("size")

    alive = proc.poll() is None
    print("ok   运行中未崩溃" if alive else "FAIL 运行中崩溃")
    if not alive:
        fails.append("crash")

    subprocess.run(["taskkill", "/F", "/T", "/IM", "SnipLite.exe"], capture_output=True)
    time.sleep(1)
    left = subprocess.run(["tasklist", "/FI", "IMAGENAME eq SnipLite.exe"],
                          capture_output=True, text=True)
    if "SnipLite.exe" in left.stdout:
        print("注意: 仍有 SnipLite.exe 残留进程")
    print("")
    if fails:
        print("FAILED:", fails)
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())