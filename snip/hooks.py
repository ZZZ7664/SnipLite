"""全局低级钩子：鼠标移动/点击/滚轮 + 少量按键。

用于控件拾取模式——因为拾取窗口是点击穿透的（否则会挡住 UIA 识别），
所以必须从系统层面拿鼠标事件。
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QThread, Signal

WH_MOUSE_LL = 14
WH_KEYBOARD_LL = 13
HC_ACTION = 0

WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MOUSEWHEEL = 0x020A
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
WM_QUIT = 0x0012

VK_ESCAPE = 0x1B
VK_RETURN = 0x0D
VK_TAB = 0x09


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wintypes.POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class GlobalHooks(QThread):
    """鼠标与键盘低级钩子。所有信号都在主线程槽里处理。"""

    mouse_moved = Signal(int, int)      # 物理屏幕坐标
    left_down = Signal(int, int)
    right_down = Signal(int, int)
    wheel = Signal(int)                 # +120 向上，-120 向下
    key_down = Signal(int, bool)        # (vk, ctrl按下)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = True
        self._tid = 0
        self._mouse_hook = 0
        self._kb_hook = 0
        self._refs = []
        self.eat_clicks = True
        self.eat_keys = True
        self._cross_cursor = 0

    # ---------- 线程 ----------

    def run(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        MOUSE_PROC = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_int,
                                        wintypes.WPARAM, wintypes.LPARAM)
        KB_PROC = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_int,
                                     wintypes.WPARAM, wintypes.LPARAM)

        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = ctypes.c_void_p
        user32.SetWindowsHookExW.argtypes = [
            ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD
        ]
        user32.SetWindowsHookExW.restype = ctypes.c_void_p
        user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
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
        user32.GetKeyState.argtypes = [ctypes.c_int]
        user32.GetKeyState.restype = ctypes.c_short
        user32.SetCursor.argtypes = [ctypes.c_void_p]
        try:
            user32.LoadCursorW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            user32.LoadCursorW.restype = ctypes.c_void_p
            # IDC_CROSS = MAKEINTRESOURCE(32515)
            self._cross_cursor = user32.LoadCursorW(None, ctypes.c_void_p(32515))
        except Exception:
            self._cross_cursor = 0

        def mouse_proc(n_code, w_param, l_param):
            try:
                if n_code == HC_ACTION:
                    if w_param == WM_MOUSEMOVE:
                        if self._cross_cursor:
                            user32.SetCursor(self._cross_cursor)
                        ms = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                        self.mouse_moved.emit(int(ms.pt.x), int(ms.pt.y))
                    elif w_param == WM_LBUTTONDOWN:
                        ms = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                        self.left_down.emit(int(ms.pt.x), int(ms.pt.y))
                        if self.eat_clicks:
                            return 1
                    elif w_param == WM_RBUTTONDOWN:
                        ms = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                        self.right_down.emit(int(ms.pt.x), int(ms.pt.y))
                        if self.eat_clicks:
                            return 1
                    elif w_param in (WM_LBUTTONUP, WM_RBUTTONUP):
                        # 只吞按下不吞抬起，抬起会落到底下窗口，弹出它的右键菜单
                        if self.eat_clicks:
                            return 1
                    elif w_param == WM_MOUSEWHEEL:
                        ms = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                        delta = ctypes.c_short((ms.mouseData >> 16) & 0xFFFF).value
                        self.wheel.emit(int(delta))
                        # 详情面板打开时（eat_clicks=False）放行，否则面板里的文本滚不动
                        if self.eat_clicks:
                            return 1
            except Exception:
                pass
            return user32.CallNextHookEx(None, n_code, w_param, l_param)

        def kb_proc(n_code, w_param, l_param):
            try:
                if n_code == HC_ACTION and w_param in (WM_KEYDOWN, WM_SYSKEYDOWN):
                    if not self.eat_keys:
                        return user32.CallNextHookEx(None, n_code, w_param, l_param)
                    kb = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    vk = int(kb.vkCode)
                    ctrl = bool(user32.GetKeyState(0x11) & 0x8000)
                    if vk == VK_ESCAPE:
                        self.key_down.emit(vk, ctrl)
                        return 1
                    if vk == VK_TAB:
                        self.key_down.emit(vk, ctrl)
                        return 1
                    if ctrl and vk == ord("C"):
                        self.key_down.emit(vk, ctrl)
                        return 1
                    if vk == VK_RETURN:
                        self.key_down.emit(vk, ctrl)
                        return 1
                    if ctrl and vk in (ord("S"), ord("V"), ord("A")):
                        self.key_down.emit(vk, ctrl)
                        return 1
            except Exception:
                pass
            return user32.CallNextHookEx(None, n_code, w_param, l_param)

        mouse_ref = MOUSE_PROC(mouse_proc)
        kb_ref = KB_PROC(kb_proc)
        self._refs = [mouse_ref, kb_ref]
        self._tid = int(kernel32.GetCurrentThreadId())
        module = kernel32.GetModuleHandleW(None)
        try:
            self._mouse_hook = user32.SetWindowsHookExW(WH_MOUSE_LL, mouse_ref, module, 0)
            self._kb_hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, kb_ref, module, 0)
        except Exception:
            pass

        msg = wintypes.MSG()
        while self._running:
            ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret in (0, -1):
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        for h in (self._mouse_hook, self._kb_hook):
            if h:
                try:
                    user32.UnhookWindowsHookEx(h)
                except Exception:
                    pass

    def stop(self) -> None:
        self._running = False
        try:
            if self._tid:
                ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        except Exception:
            pass
        # 只等一小会儿：这个调用出现在主线程里（选中控件后要立刻收尾），
        # 等太久会让界面卡顿，也会拖慢正在派发的钩子事件
        self.wait(600)