"""应用层 OCR 链路：识别 → 自动复制 → 结果面板。"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)

from snip.app import SnipLiteApp  # noqa: E402

core = SnipLiteApp(app)
img = QGuiApplication  # noqa: F841

from PySide6.QtGui import QImage  # noqa: E402

src = QImage(os.path.join(ROOT, "tests", "ocr_input.png"))
print("输入图:", src.width(), "x", src.height())

core._run_ocr(src, "测试识别")
print("已提交识别，等待结果…")


def check():
    panel = core._ocr_panel
    if panel is None:
        print("FAIL 没有弹出结果面板")
    else:
        text = panel.text()
        clip = QApplication.clipboard().text()
        print(f"面板可见={panel.isVisible()} 文本长度={len(text)}")
        print("首行:", text.split("\n")[0] if text else "")
        print(f"剪贴板({len(clip)} 字符) 与面板一致:", clip == text)
        panel.grab().save(os.path.join(ROOT, "tests", "out_ocr_panel_live.png"))
        print("OK" if text.strip() and clip == text else "FAIL")
        panel.close()
    core.quit()


QTimer.singleShot(3000, check)
QTimer.singleShot(9000, app.quit)
app.exec()
print("DONE")