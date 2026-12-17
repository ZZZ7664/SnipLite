"""性能基准：遮罩重绘 / 导出耗时。"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QPoint, QRect, QRectF
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

from snip.config import Config
from snip.overlay import CaptureOverlay, grab_virtual_desktop
from snip.shapes import NumberShape, RectShape

app = QApplication(sys.argv)
base, rect, dpr = grab_virtual_desktop()
print(f"base {base.width()}x{base.height()} dpr={dpr} rect={rect.getRect()}")

t0 = time.perf_counter()
ov = CaptureOverlay(base, rect, Config(), dpr)
print(f"overlay 初始化: {(time.perf_counter()-t0)*1000:.1f} ms")

ov._state = "ready"
ov._sel = QRect(200, 150, 1000, 650)
for i in range(6):
    ov._shapes.append(RectShape(QPoint(250 + i * 40, 200), QPoint(400 + i * 40, 320), "#f5222d", 2))
ov._shapes.append(NumberShape(QPoint(600, 400), 3, "#f5222d", 26))
ov._cursor_pos = QPoint(800, 500)

pm = QPixmap(ov.size())
# 预热
for _ in range(3):
    ov.render(pm)

N = 30
t0 = time.perf_counter()
for _ in range(N):
    ov.render(pm)
dt = (time.perf_counter() - t0) / N * 1000
print(f"遮罩整帧重绘: {dt:.1f} ms  ({1000/dt:.0f} FPS 上限)")

N = 10
t0 = time.perf_counter()
for _ in range(N):
    ov.result_image()
dt = (time.perf_counter() - t0) / N * 1000
img = ov.result_image()
print(f"导出图像: {dt:.1f} ms  -> {img.width()}x{img.height()}")

# 贴图窗口绘制
from snip.pin import PinWindow
pin = PinWindow(img, Config(), QPoint(100, 100))
pin.show()
app.processEvents()
pm2 = QPixmap(pin.size())
for _ in range(3):
    pin.render(pm2)
t0 = time.perf_counter()
for _ in range(30):
    pin.render(pm2)
print(f"贴图重绘: {(time.perf_counter()-t0)/30*1000:.1f} ms")
pin.close()
ov.close()