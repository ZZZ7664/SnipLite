"""完整场景联调：截图 → 标注 → 复制 / 贴图 → 校验结果。"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

ROOT = r"C:\Users\ZZZ7664\Doubao\chats\2026-12-15\new-chat-1\SnipLite"
PY = r"C:\Users\ZZZ7664\AppData\Local\Programs\Python\Python313\python.exe"
sys.path.insert(0, ROOT)

u = ctypes.windll.user32
VK_F1, VK_ENTER, VK_ESC, VK_CTRL, VK_T = 0x70, 0x0D, 0x1B, 0x11, 0x54
LD, LU = 0x0002, 0x0004

fails = []


def load_capture_hotkey() -> str:
    """跟随用户实际配置的截图热键，避免测试写死 F1。"""
    import json
    from pathlib import Path
    cfg_path = Path(os.environ.get("APPDATA", "")) / "SnipLite" / "config.json"
    try:
        return json.loads(cfg_path.read_text(encoding="utf-8")).get("hotkey_capture", "F1")
    except Exception:
        return "F1"


def send_combo(combo: str) -> None:
    from snip.winutil import MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, parse_hotkey
    mods, vk = parse_hotkey(combo)
    mod_keys = []
    if mods & MOD_ALT:
        mod_keys.append(0x12)
    if mods & MOD_CONTROL:
        mod_keys.append(0x11)
    if mods & MOD_SHIFT:
        mod_keys.append(0x10)
    if mods & MOD_WIN:
        mod_keys.append(0x5B)
    for k in mod_keys:
        u.keybd_event(k, 0, 0, 0)
        time.sleep(0.03)
    u.keybd_event(vk, 0, 0, 0)
    time.sleep(0.06)
    u.keybd_event(vk, 0, 2, 0)
    time.sleep(0.03)
    for k in reversed(mod_keys):
        u.keybd_event(k, 0, 2, 0)
        time.sleep(0.03)


def log(msg):
    print(msg, flush=True)


def check(name, cond, extra=""):
    if cond:
        log(f"ok   {name}")
    else:
        log(f"FAIL {name} {extra}")
        fails.append(name)


def press(vk):
    u.keybd_event(vk, 0, 0, 0)
    time.sleep(0.05)
    u.keybd_event(vk, 0, 2, 0)


def ctrl_press(vk):
    u.keybd_event(VK_CTRL, 0, 0, 0)
    time.sleep(0.05)
    press(vk)
    u.keybd_event(VK_CTRL, 0, 2, 0)


def move(x, y):
    u.SetCursorPos(int(x), int(y))
    time.sleep(0.03)


def drag(x1, y1, x2, y2, steps=10):
    move(x1, y1)
    time.sleep(0.08)
    u.mouse_event(LD, 0, 0, 0, 0)
    time.sleep(0.12)
    for i in range(1, steps + 1):
        move(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps)
    time.sleep(0.15)
    u.mouse_event(LU, 0, 0, 0, 0)
    time.sleep(0.4)


def count_red(img):
    n = 0
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            c = img.pixelColor(x, y)
            if c.red() > 175 and c.green() < 95 and c.blue() < 95:
                n += 1
    return n


def find_pin_window():
    found = []
    EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, lparam):
        buf = ctypes.create_unicode_buffer(256)
        u.GetWindowTextW(hwnd, buf, 256)
        if u.IsWindowVisible(hwnd) and "SnipLite 贴图" in buf.value:
            found.append(hwnd)
        return True

    u.EnumWindows(EnumProc(cb), 0)
    return found


def main():
    capture_key = load_capture_hotkey()
    log(f"使用截图热键: {capture_key}")

    proc = subprocess.Popen([PY, "main.py"], cwd=ROOT,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    time.sleep(4)
    check("程序启动", proc.poll() is None)

    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv)  # noqa: F841
    QApplication.clipboard().clear()

    # ---------- 场景 A：截图 + 画矩形 + 复制 ----------
    send_combo(capture_key)
    time.sleep(1.3)
    drag(450, 450, 1350, 1050)

    press(0x52)  # R = 矩形工具
    time.sleep(0.3)
    drag(560, 560, 900, 760, steps=6)
    time.sleep(0.4)

    press(VK_ENTER)
    time.sleep(1.0)

    img = QApplication.clipboard().image()
    check("复制得到图像", not img.isNull(), f"{img.width()}x{img.height()}")
    if not img.isNull():
        log(f"     尺寸 {img.width()}x{img.height()}")
        red = count_red(img)
        check("标注矩形已渲染进结果", red > 60, f"红色像素={red}")

    # ---------- 场景 B：截图 + 贴图 ----------
    send_combo(capture_key)
    time.sleep(1.3)
    drag(400, 350, 1100, 800)
    ctrl_press(VK_T)
    time.sleep(1.2)

    pins = find_pin_window()
    check("贴图窗口已创建", len(pins) > 0, f"找到 {len(pins)} 个")

    if pins:
        # 贴图应置顶：检查窗口样式
        GWL_EXSTYLE = -20
        ex = u.GetWindowLongW(pins[0], GWL_EXSTYLE)
        check("贴图窗口置顶(WS_EX_TOPMOST)", bool(ex & 0x00000008), f"exstyle={hex(ex)}")
        # 测试滚轮缩放：记录窗口矩形后滚动
        class RECT(ctypes.Structure):
            _fields_ = [("l", wintypes.LONG), ("t", wintypes.LONG),
                        ("r", wintypes.LONG), ("b", wintypes.LONG)]
        rc1 = RECT()
        u.GetWindowRect(pins[0], ctypes.byref(rc1))
        move((rc1.l + rc1.r) // 2, (rc1.t + rc1.b) // 2)
        time.sleep(0.2)
        u.mouse_event(0x0800, 0, 0, 120, 0)  # 滚轮向上
        time.sleep(0.5)
        rc2 = RECT()
        u.GetWindowRect(pins[0], ctypes.byref(rc2))
        w1, w2 = rc1.r - rc1.l, rc2.r - rc2.l
        check("滚轮放大生效", w2 > w1, f"{w1} -> {w2}")

        # Esc 关闭贴图
        press(VK_ESC)
        time.sleep(0.6)
        check("Esc 关闭贴图", len(find_pin_window()) == 0)

    # ---------- 收尾 ----------
    send_combo(capture_key)
    time.sleep(1.0)
    press(VK_ESC)
    time.sleep(0.4)

    alive = proc.poll() is None
    check("程序全程未崩溃", alive)
    proc.terminate()
    try:
        out = proc.stdout.read().decode("utf-8", "ignore")
    except Exception:
        out = ""
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
    if out.strip():
        log("---- program stderr ----")
        log(out[-2000:])

    log("")
    if fails:
        log(f"FAILED: {fails}")
        return 1
    log("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())