"""Windows 平台能力：全局热键、DPI 感知、前台窗口处理"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QThread, Signal

# ---- Win32 常量 ----
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

MOD_MAP = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "super": MOD_WIN,
    "meta": MOD_WIN,
}

VK_MAP = {
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "return": 0x0D,
    "esc": 0x1B, "escape": 0x1B, "space": 0x20,
    "pageup": 0x21, "pagedown": 0x22, "end": 0x23, "home": 0x24,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "insert": 0x2D, "delete": 0x2E, "del": 0x2E,
    "printscreen": 0x2C, "prtsc": 0x2C, "pause": 0x13,
    "`": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD,
    ";": 0xBA, "'": 0xDE, ",": 0xBC, ".": 0xBE, "/": 0xBF, "\\": 0xDC,
}
for _i in range(1, 25):
    VK_MAP[f"f{_i}"] = 0x6F + _i


def parse_hotkey(text: str) -> tuple[int, int]:
    """把 'Ctrl+Shift+F1' 解析为 (modifiers, vk)。失败抛 ValueError。"""
    if not text or not text.strip():
        raise ValueError("热键为空")
    parts = [p for p in text.replace("+", " ").split() if p]
    mods, vk = 0, 0
    for p in parts:
        low = p.strip().lower()
        if low in MOD_MAP:
            mods |= MOD_MAP[low]
        elif low in VK_MAP:
            vk = VK_MAP[low]
        elif len(low) == 1 and (low.isalnum()):
            vk = ord(low.upper())
        else:
            raise ValueError(f"无法识别的按键: {p}")
    if vk == 0:
        raise ValueError("热键缺少主按键，例如 F1")
    return mods, vk


# 鼠标侧键：RegisterHotKey 不支持，只能靠鼠标低级钩子监听
MOUSE_BUTTON_ALIASES = {
    "xbutton1": "xbutton1", "xbuttondown1": "xbutton1",
    "mouse4": "xbutton1", "side1": "xbutton1", "back": "xbutton1",
    "xbutton2": "xbutton2", "xbuttondown2": "xbutton2",
    "mouse5": "xbutton2", "side2": "xbutton2", "forward": "xbutton2",
}
MOUSE_BUTTON_LABELS = {"xbutton1": "鼠标侧键1", "xbutton2": "鼠标侧键2"}


def mouse_hotkey_name(text: str) -> str | None:
    """热键文本如果是鼠标侧键，返回 'xbutton1'/'xbutton2'，否则 None。"""
    key = str(text or "").strip().lower()
    return MOUSE_BUTTON_ALIASES.get(key)


def hotkey_label(text: str) -> str:
    """给用户看的名字：鼠标侧键显示成中文，键盘组合原样返回。"""
    m = mouse_hotkey_name(text)
    return MOUSE_BUTTON_LABELS.get(m, str(text)) if m else str(text)


WM_XBUTTONDOWN = 0x020B
WH_MOUSE_LL_LOCAL = 14
XBUTTON1 = 0x0001
XBUTTON2 = 0x0002


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wintypes.POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class MouseButtonHotkeys(QThread):
    """鼠标侧键热键：低级鼠标钩子监听 XBUTTON1/2。

    只有被绑定成热键的那一侧才会被吞掉，其余侧键交给系统（浏览器的前进后退照常）。
    """

    triggered = Signal(str)  # 'xbutton1' / 'xbutton2'

    def __init__(self, names, parent=None):
        super().__init__(parent)
        self._names = {str(n).lower() for n in names}
        self._running = True
        self._tid = 0
        self._hook = 0
        self._proc_ref = None

    def run(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_int,
                                      wintypes.WPARAM, wintypes.LPARAM)

        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = ctypes.c_void_p
        user32.SetWindowsHookExW.argtypes = [
            ctypes.c_int, HOOKPROC, ctypes.c_void_p, wintypes.DWORD
        ]
        user32.SetWindowsHookExW.restype = ctypes.c_void_p
        user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
        user32.UnhookWindowsHookEx.restype = wintypes.BOOL
        user32.CallNextHookEx.argtypes = [
            ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM
        ]
        user32.CallNextHookEx.restype = ctypes.c_int
        user32.GetMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT
        ]
        user32.GetMessageW.restype = ctypes.c_int
        user32.PostThreadMessageW.argtypes = [
            wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
        ]

        def proc(n_code, w_param, l_param):
            try:
                if n_code == HC_ACTION and w_param == WM_XBUTTONDOWN:
                    ms = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                    btn = (int(ms.mouseData) >> 16) & 0xFFFF
                    name = "xbutton1" if btn == XBUTTON1 else (
                        "xbutton2" if btn == XBUTTON2 else "")
                    if name and name in self._names:
                        self.triggered.emit(name)
                        return 1  # 吞掉，否则浏览器会同时后退/前进
            except Exception:
                pass
            return user32.CallNextHookEx(None, n_code, w_param, l_param)

        self._proc_ref = HOOKPROC(proc)  # 保留引用，否则回调被回收会崩
        self._tid = int(kernel32.GetCurrentThreadId())
        try:
            self._hook = user32.SetWindowsHookExW(
                WH_MOUSE_LL_LOCAL, self._proc_ref, kernel32.GetModuleHandleW(None), 0
            )
        except Exception:
            self._hook = 0

        msg = wintypes.MSG()
        while self._running:
            ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret in (0, -1):
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        if self._hook:
            try:
                user32.UnhookWindowsHookEx(self._hook)
            except Exception:
                pass

    def stop(self) -> None:
        self._running = False
        try:
            if self._tid:
                ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        except Exception:
            pass
        self.wait(1200)


class HotkeyThread(QThread):
    """独立线程注册全局热键并用消息循环接收 WM_HOTKEY。

    triggered 信号携带注册时使用的热键 id。
    """

    triggered = Signal(int)
    failed = Signal(list)  # 注册失败的热键 id 列表

    def __init__(self, bindings: list[tuple[int, str]], parent=None):
        super().__init__(parent)
        self._bindings = bindings
        self._thread_id = 0
        self._running = True
        self._ready = False

    def run(self) -> None:
        user32 = ctypes.windll.user32
        user32.RegisterHotKey.argtypes = [
            wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT
        ]
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.UnregisterHotKey.restype = wintypes.BOOL
        user32.GetMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT
        ]
        user32.GetMessageW.restype = ctypes.c_int
        user32.PostThreadMessageW.argtypes = [
            wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
        ]

        self._thread_id = int(ctypes.windll.kernel32.GetCurrentThreadId())
        registered: list[int] = []
        failed: list[int] = []
        for hid, combo in self._bindings:
            try:
                mods, vk = parse_hotkey(combo)
            except ValueError:
                failed.append(hid)
                continue
            if user32.RegisterHotKey(None, hid, mods | MOD_NOREPEAT, vk):
                registered.append(hid)
            else:
                failed.append(hid)
        self._ready = True
        if failed:
            self.failed.emit(failed)

        msg = wintypes.MSG()
        while self._running:
            ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret in (0, -1):
                break
            if msg.message == WM_HOTKEY:
                self.triggered.emit(int(msg.wParam))
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        for hid in registered:
            user32.UnregisterHotKey(None, hid)

    def stop(self) -> None:
        self._running = False
        try:
            if self._thread_id:
                ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        except Exception:
            pass
        self.wait(1200)


def set_process_dpi_awareness() -> None:
    """让进程使用 Per-Monitor-V2 DPI 感知，保证截图坐标为物理像素。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def set_window_topmost_nofocus(hwnd: int) -> None:
    """置顶但不激活窗口，避免打断用户当前操作。"""
    try:
        HWND_TOPMOST = -1
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_NOACTIVATE = 0x0010
        ctypes.windll.user32.SetWindowPos(
            wintypes.HWND(hwnd), wintypes.HWND(HWND_TOPMOST),
            0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )
    except Exception:
        pass


WH_KEYBOARD_LL = 13
HC_ACTION = 0
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
VK_ESCAPE = 0x1B
GA_ROOT = 2


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class EscapeWatcher(QThread):
    """低级键盘钩子：仅当鼠标悬停在贴图窗口上时，把 Esc 交给本程序处理。

    这样贴图无需获得焦点也能用 Esc 关闭，同时不会影响其他程序的 Esc。
    """

    escaped = Signal()

    def __init__(self, hwnd_provider, parent=None):
        super().__init__(parent)
        self._hwnd_provider = hwnd_provider
        self._running = True
        self._tid = 0
        self._hook = 0
        self._proc_ref = None

    def run(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_int,
                                      wintypes.WPARAM, wintypes.LPARAM)

        # 64 位下必须显式声明句柄类型，否则返回值被截断为 32 位导致安装失败
        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = ctypes.c_void_p
        user32.SetWindowsHookExW.argtypes = [
            ctypes.c_int, HOOKPROC, ctypes.c_void_p, wintypes.DWORD
        ]
        user32.SetWindowsHookExW.restype = ctypes.c_void_p
        user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
        user32.UnhookWindowsHookEx.restype = wintypes.BOOL
        user32.CallNextHookEx.argtypes = [
            ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM
        ]
        user32.CallNextHookEx.restype = ctypes.c_int
        user32.WindowFromPoint.argtypes = [wintypes.POINT]
        user32.WindowFromPoint.restype = ctypes.c_void_p
        user32.GetAncestor.argtypes = [ctypes.c_void_p, wintypes.UINT]
        user32.GetAncestor.restype = ctypes.c_void_p
        user32.GetMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT
        ]
        user32.GetMessageW.restype = ctypes.c_int
        user32.PostThreadMessageW.argtypes = [
            wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
        ]

        def proc(n_code, w_param, l_param):
            try:
                if n_code == HC_ACTION and w_param in (WM_KEYDOWN, WM_SYSKEYDOWN):
                    kb = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    if kb.vkCode == VK_ESCAPE:
                        targets = self._hwnd_provider()
                        if targets:
                            pt = wintypes.POINT()
                            user32.GetCursorPos(ctypes.byref(pt))
                            under = user32.WindowFromPoint(pt)
                            if under:
                                root = user32.GetAncestor(under, GA_ROOT)
                                if root and int(root) in targets:
                                    self.escaped.emit()
                                    return 1  # 吞掉这次 Esc
            except Exception:
                pass
            return user32.CallNextHookEx(None, n_code, w_param, l_param)

        self._proc_ref = HOOKPROC(proc)  # 必须保留引用，否则回调被回收导致崩溃
        self._tid = int(kernel32.GetCurrentThreadId())
        try:
            self._hook = user32.SetWindowsHookExW(
                WH_KEYBOARD_LL, self._proc_ref, kernel32.GetModuleHandleW(None), 0
            )
        except Exception:
            self._hook = 0

        msg = wintypes.MSG()
        while self._running:
            ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret in (0, -1):
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        if self._hook:
            try:
                user32.UnhookWindowsHookEx(self._hook)
            except Exception:
                pass

    def stop(self) -> None:
        self._running = False
        try:
            if self._tid:
                ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        except Exception:
            pass
        self.wait(1200)