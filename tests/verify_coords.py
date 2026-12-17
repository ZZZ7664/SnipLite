"""验证：屏幕预览中的标注位置 == 导出图像中的标注位置（按 dpr 换算）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication

from snip.config import Config
from snip.overlay import CaptureOverlay, grab_virtual_desktop
from snip.shapes import ArrowShape, RectShape

TEST_COLOR = "#00f0ff"  # 避免和桌面颜色撞色


def bbox_of(img, color_name, tol=40):
    target = QColor(color_name)
    xs, ys = [], []
    step = 1
    for y in range(0, img.height(), step):
        for x in range(0, img.width(), step):
            c = img.pixelColor(x, y)
            if (abs(c.red() - target.red()) < tol and
                    abs(c.green() - target.green()) < tol and
                    abs(c.blue() - target.blue()) < tol):
                xs.append(x)
                ys.append(y)
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


app = QApplication(sys.argv)
base, rect, dpr = grab_virtual_desktop()
print(f"屏幕 {rect.width()}x{rect.height()} dpr={dpr}")

ov = CaptureOverlay(base, rect, Config(), dpr)
sel = QRect(200, 150, 600, 400)
ov._state = "ready"
ov._sel = sel

r1 = RectShape(QPoint(250, 200), QPoint(500, 350), TEST_COLOR, 3)
ar = ArrowShape(QPoint(320, 400), QPoint(700, 300), TEST_COLOR, 3)
ov._shapes = [r1, ar]

# ---- 预览 ----
pm = QPixmap(ov.size())
ov.render(pm)
prev = pm.toImage()
pb = bbox_of(prev, TEST_COLOR)
print("预览中标注 bbox:", pb, " 期望靠近 (250,200)-(500,350)")

# ---- 导出 ----
exp = ov.result_image()
eb = bbox_of(exp, TEST_COLOR)
print("导出图中标注 bbox:", eb, " 期望靠近 (75,75)-(450,300)")

ok = True
if pb is None or eb is None:
    print("FAIL 没找到标注像素")
    ok = False
else:
    # 预览 bbox 相对选区左上角的偏移
    p_rel = (pb[0] - sel.x(), pb[1] - sel.y(), pb[2] - sel.x(), pb[3] - sel.y())
    e_logical = (eb[0] / dpr, eb[1] / dpr, eb[2] / dpr, eb[3] / dpr)
    print(f"预览相对偏移: {p_rel}")
    print(f"导出换算回逻辑: {tuple(round(v, 1) for v in e_logical)}")
    for i in range(4):
        if abs(p_rel[i] - e_logical[i]) > 3:
            print(f"FAIL 第 {i} 个边界不一致: {p_rel[i]} vs {e_logical[i]}")
            ok = False
    # 预览中的矩形左上角应贴着鼠标起点 (250,200)
    if abs(pb[0] - 250) > 4 or abs(pb[1] - 200) > 4:
        print(f"FAIL 预览位置偏移: 左上角应为 (250,200)，实际 ({pb[0]},{pb[1]})")
        ok = False

ov.close()
print("PASS 预览与导出位置一致" if ok else "检查失败")
sys.exit(0 if ok else 1)