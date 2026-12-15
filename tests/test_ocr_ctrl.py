"""OCR / 控件拾取功能验证（不需要真实操作鼠标）。"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)

from snip import ocr, uia  # noqa: E402
from snip.ocr import OcrWorker  # noqa: E402
from snip.ocr_panel import OcrPanel  # noqa: E402

ok = True


def check(name: str, cond: bool, detail: str = "") -> None:
    global ok
    print(f"[{'OK ' if cond else 'FAIL'}] {name} {detail}")
    if not cond:
        ok = False


# ---------- 1. 依赖可用性 ----------
check("OCR 可用", ocr.available(), f"语言={ocr.language()} 错误={ocr.last_error()}")
check("UIA 可用", uia.available(), f"错误={uia.last_error()}")

# ---------- 2. OCR 识别 ----------
src = os.path.join(ROOT, "tests", "ocr_input.png")
check("测试图存在", os.path.exists(src), src)


class Receiver:
    def __init__(self):
        self.result = None
        self.error = None

    def on_done(self, r):
        self.result = r

    def on_fail(self, m):
        self.error = m


rcv = Receiver()
worker = OcrWorker()
worker.finished.connect(rcv.on_done)
worker.failed.connect(rcv.on_fail)

img = QImage(src)
check("测试图加载", not img.isNull(), f"{img.width()}x{img.height()}")

t0 = time.perf_counter()
worker.recognize(img)

deadline = time.time() + 15
while rcv.result is None and rcv.error is None and time.time() < deadline:
    app.processEvents()
    time.sleep(0.01)

elapsed = (time.perf_counter() - t0) * 1000
if rcv.error:
    check("OCR 识别", False, rcv.error)
else:
    text = (rcv.result.text if rcv.result else "") or ""
    print(f"       耗时 {elapsed:.0f}ms，{len(rcv.result.lines) if rcv.result else 0} 行")
    for line in text.split("\n"):
        print(f"       | {line}")
    check("OCR 有结果", bool(text.strip()), f"{len(text)} 字符")
    check("OCR 中文无多余空格", "学 生" not in text and "体质" in text)
    check("OCR 识别英文", "OCR" in text.replace(" ", ""))
    if rcv.result and rcv.result.lines:
        r = rcv.result.lines[0].rect
        check("OCR 返回行坐标", r[2] > r[0] and r[3] > r[1],
              f"({r[0]:.0f},{r[1]:.0f})-({r[2]:.0f},{r[3]:.0f})")

# ---------- 3. UIA 取控件 ----------
import ctypes  # noqa: E402

pt = ctypes.wintypes.POINT()
ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
ctrl = uia.control_at(pt.x, pt.y)
check("UIA 光标处取控件", ctrl is not None, f"({pt.x},{pt.y})")
if ctrl is not None:
    info = uia.describe(ctrl)
    print(f"       控件: {info.control_type} / class={info.class_name!r} "
          f"/ rect={info.rect} / 文本来源={info.text_source!r}")
    check("控件有矩形", info.width > 0 and info.height > 0,
          f"{info.width}x{info.height}")
    chain = uia.chain_of(ctrl, 6)
    check("控件父链", len(chain) >= 2, f"{len(chain)} 层")
    if info.text:
        print(f"       文本预览: {info.text[:60]!r}")

# ---------- 4. OCR 面板 ----------
panel = OcrPanel("测试文本 line1\nline2", "单元测试")
panel.resize(540, 380)
pimg = QImage(540, 380, QImage.Format.Format_ARGB32)
pimg.fill(Qt.GlobalColor.transparent)
panel.render(pimg)
check("OCR 面板渲染", not pimg.isNull())
out_panel = os.path.join(ROOT, "tests", "out_ocr_panel.png")
pimg.save(out_panel)
check("面板截图保存", os.path.exists(out_panel), out_panel)
panel.close()

# ---------- 5. 控件识别层绘制 ----------
from snip.control_overlay import ControlOverlay  # noqa: E402

W2, H2 = 900, 600
base_pm = QPixmap(W2, H2)
base_pm.fill(QColor("#f0f0f0"))
dark_pm = QPixmap(W2, H2)
dark_pm.fill(QColor("#303030"))
co = ControlOverlay(base_pm, dark_pm, QRect(0, 0, W2, H2), 1.0)
co._info = uia.ControlInfo(
    control_type="ButtonControl", type_cn="按钮", name="登录",
    class_name="Button", automation_id="btnLogin",
    rect=(120, 120, 420, 200), text="登录", text_source="Name",
)
co._chain = [None, None, None]
co._idx = 1
pimg2 = QImage(W2, H2, QImage.Format.Format_ARGB32)
pimg2.fill(Qt.GlobalColor.black)
co.render(pimg2)
check("控件层渲染", not pimg2.isNull())
check("控件矩形换算", co._rect_logical() == QRect(120, 120, 300, 80),
      str(co._rect_logical().getRect()))
out_pick = os.path.join(ROOT, "tests", "out_picker.png")
pimg2.save(out_pick)
check("控件层截图保存", os.path.exists(out_pick), out_pick)

# ---------- 6. 截图界面上的 OCR 动作 ----------
from snip.config import Config  # noqa: E402
from snip.overlay import CaptureOverlay  # noqa: E402

cfg = Config()
overlay = CaptureOverlay(img, QRect(0, 0, img.width(), img.height()), cfg, 1.0)
got: dict = {}
overlay.finished.connect(lambda im, act: got.update(img=im, act=act))
overlay._sel = QRect(0, 0, img.width(), img.height())
overlay._state = "ready"
overlay._finish("ocr")
check("截图界面 OCR 动作", got.get("act") == "ocr" and got.get("img") is not None,
      f"action={got.get('act')} 图={got.get('img').width() if got.get('img') else 0}px")

# ---------- 7. 图标 ----------
from snip.icons import SVGS, svg_icon  # noqa: E402

for name in ("ocr", "control"):
    check(f"图标 {name}", name in SVGS and not svg_icon(name).isNull())

print()
print("RESULT:", "ALL PASS" if ok else "HAS FAILURE")
sys.exit(0 if ok else 1)