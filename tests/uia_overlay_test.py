"""关键验证：全屏遮罩窗口显示时，UIA 是否还能识别下层控件。"""
import ctypes
import sys

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

import uiautomation as auto

u = ctypes.windll.user32
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
WS_EX_TOOLWINDOW = 0x00000080


class Overlay(QWidget):
    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setGeometry(QGuiApplication.primaryScreen().geometry())
        self.click_through = False

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(255, 0, 0, 40))
        p.setPen(QPen(QColor(255, 60, 60), 3))
        p.drawRect(self.rect().adjusted(2, 2, -2, -2))


app = QApplication(sys.argv)
ov = Overlay()
ov.show()
app.processEvents()

screen = QGuiApplication.primaryScreen()
cx = int(screen.geometry().center().x() * screen.devicePixelRatio())
cy = int(screen.geometry().center().y() * screen.devicePixelRatio())

hwnd = int(ov.winId())
print("overlay hwnd:", hwnd, "geometry:", ov.geometry().getRect())


def probe(label):
    c = auto.ControlFromPoint(cx, cy)
    try:
        rect = c.BoundingRectangle
        r = (rect.left, rect.top, rect.right, rect.bottom)
    except Exception:
        r = None
    print(f"{label}: {c.ControlTypeName} name={(c.Name or '')[:30]!r} "
          f"class={(c.ClassName or '')[:40]!r} rect={r}")
    try:
        print(f"   native hwnd={c.NativeWindowHandle}")
    except Exception:
        pass
    return c


print("\n[1] 普通置顶遮罩")
c1 = probe("  result")

print("\n[2] 加 WS_EX_TRANSPARENT（点击穿透）+ 极低不透明度")
ex = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
u.SetWindowLongW(hwnd, GWL_EXSTYLE, ex | WS_EX_TRANSPARENT | WS_EX_LAYERED)
ov.setWindowOpacity(0.02)
app.processEvents()
c2 = probe("  result")

print("\n[3] 隐藏遮罩")
ov.hide()
app.processEvents()
c3 = probe("  result")

ov.close()
print("\n结论:")
print("  普通遮罩是否挡住下层:", "是" if (c1.ClassName or "") not in (c3.ClassName or "") else "否")