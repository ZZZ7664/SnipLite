"""真实 Windows 平台检查：字体可用性 + 真实抓屏。"""
import sys

sys.path.insert(0, r"C:\Users\ZZZ7664\Doubao\chats\2026-12-15\new-chat-1\SnipLite")

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QImage, QPainter
from PySide6.QtWidgets import QApplication

from snip.overlay import grab_virtual_desktop

app = QApplication(sys.argv)

fams = QFontDatabase.families()
print("font families:", len(fams))
for want in ("Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "Consolas"):
    print(f"  {want}: {'YES' if want in fams else 'no'}")

# 渲染文字确认字形
img = QImage(600, 160, QImage.Format.Format_RGB32)
img.fill(QColor("#202020"))
p = QPainter(img)
p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
p.setPen(QColor("#ffffff"))
f = QFont("Microsoft YaHei UI")
f.setPixelSize(28)
p.setFont(f)
p.drawText(QPoint(20, 50), "中文渲染测试 SnipLite 123")
p.drawText(QPoint(20, 110), "序号 1 2 3 矩形 椭圆")
p.end()
img.save(r"C:\Users\ZZZ7664\Doubao\chats\2026-12-15\new-chat-1\SnipLite\tests\out_text.png")

base, rect, dpr = grab_virtual_desktop()
print("desktop rect:", rect, "dpr:", dpr, "image:", base.width(), "x", base.height())
ok = base.save(r"C:\Users\ZZZ7664\Doubao\chats\2026-12-15\new-chat-1\SnipLite\tests\out_screen.png")
print("grab saved:", ok)

for s in QGuiApplication.screens():
    print("  screen:", s.name(), s.geometry(), "dpr", s.devicePixelRatio())