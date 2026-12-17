"""验证：打开设置界面时全局热键被注销，关闭后自动恢复。"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog

app = QApplication(sys.argv)

from snip.app import SettingsDialog, SnipLiteApp  # noqa: E402

core = SnipLiteApp(app)
core._start_hotkeys()

calls: list[str] = []
_orig_start = core._start_hotkeys
_orig_stop = core._stop_hotkeys


def rec_start():
    calls.append("start")
    _orig_start()


def rec_stop():
    calls.append("stop")
    _orig_stop()


core._start_hotkeys = rec_start
core._stop_hotkeys = rec_stop


def close_dialog():
    for w in app.topLevelWidgets():
        if isinstance(w, SettingsDialog):
            # 模拟用户点"取消"
            w.reject()


QTimer.singleShot(1200, close_dialog)
QTimer.singleShot(2400, app.quit)

core.open_settings()

during = calls[:2]
print("调用顺序:", calls)
print("打开期间热键已停止:", during[:1] == ["stop"])
print("关闭后热键已恢复:", during[-1:] == ["start"] and core._hk is not None)
print("RESULT:", "PASS" if during == ["stop", "start"] and core._hk else "FAIL")

core._stop_hotkeys()
core.tray.hide()