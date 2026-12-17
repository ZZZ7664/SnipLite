"""验证「控件没有可读文本时的 OCR 兜底」：多套预处理里至少有一套能认出文字。"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import ctypes  # noqa: E402
from ctypes import wintypes  # noqa: E402

from PySide6.QtCore import QRect, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from snip import uia  # noqa: E402
from snip.overlay import grab_virtual_desktop  # noqa: E402

app = QApplication(sys.argv)

base, rect, dpr = grab_virtual_desktop()
print(f"桌面 {rect.getRect()} dpr={dpr} 图 {base.width()}×{base.height()}")

pt = wintypes.POINT()
ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
control = uia.control_at(pt.x, pt.y)
if control is None:
    print("鼠标下没有控件")
    sys.exit(1)
info = uia.describe(control)
print(f"控件 {info.control_type} name={info.name!r} rect={info.rect} text={info.text[:30]!r}")

from PySide6.QtGui import QPixmap  # noqa: E402

from snip.control_overlay import ControlOverlay  # noqa: E402

pm = QPixmap.fromImage(base)
co = ControlOverlay(pm, pm, rect, dpr)
co._info = info
img = co._region_image()
if img is None:
    print("没裁出区域")
    sys.exit(1)
out = os.path.join(ROOT, "tests", "out_region.png")
img.save(out)
print(f"裁出 {img.width()}×{img.height()} → {out}")

from snip.ocr import RegionOcr, region_variants  # noqa: E402

print(f"候选图 {len(region_variants(img))} 套")

ro = RegionOcr()
got = {}


def done(text: str) -> None:
    got["text"] = text
    app.quit()


ro.finished.connect(done)
t0 = time.perf_counter()
ro.start(img)
QTimer.singleShot(20000, app.quit)
app.exec()
cost = (time.perf_counter() - t0) * 1000

text = got.get("text", "")
print(f"OCR {cost:.0f}ms → {len(text)} 字符")
print(f"识别文本（前 120 字）：{text[:120]!r}")
ok = bool(text.strip())
print("RESULT:", "PASS" if ok else "FAIL（这块区域确实认不出，换一行字再试）")
sys.exit(0 if ok else 1)