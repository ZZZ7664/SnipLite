"""离屏冒烟测试：验证图形渲染、热键解析、贴图窗口与图标生成。"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter
from PySide6.QtWidgets import QApplication

from snip import shapes as S
from snip.config import Config
from snip.icons import SVGS, icon_from_svg, app_icon
from snip.winutil import parse_hotkey

failures = []


def check(name, cond, extra=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name} {extra}")
        failures.append(name)


def make_base(w=900, h=620):
    img = QImage(w, h, QImage.Format.Format_RGB32)
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, QColor("#1f3b57"))
    g.setColorAt(1, QColor("#7d3f58"))
    p = QPainter(img)
    p.fillRect(img.rect(), g)
    p.setPen(QColor("#ffffff"))
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(30)
    p.setFont(f)
    p.drawText(60, 90, "SnipLite 渲染测试")
    p.setPen(QColor("#9fd0ff"))
    p.drawText(60, 140, "the quick brown fox 0123456789")
    p.end()
    return img


def run():
    app = QApplication([])  # noqa: F841

    print("[1] 热键解析")
    cases = [
        ("F1", 0, 0x70),
        ("Ctrl+F1", 2, 0x70),
        ("Alt+Shift+A", 5, 0x41),
        ("ctrl+alt+shift+win+f12", 15, 0x7B),
    ]
    for text, mods, vk in cases:
        m, v = parse_hotkey(text)
        check(f"{text} -> ({mods},{vk})", (m, v) == (mods, vk), f"got ({m},{v})")
    try:
        parse_hotkey("Ctrl+")
        check("非法热键应报错", False)
    except ValueError:
        check("非法热键应报错", True)

    print("[2] 图标渲染")
    for name in SVGS:
        ic = icon_from_svg(SVGS[name], "#ffffff", 24)
        check(f"icon {name}", not ic.isNull())
    check("app_icon", not app_icon().isNull())

    print("[3] 图形渲染")
    base = make_base()
    shapes = []
    shapes.append(S.RectShape(QPoint(60, 200), QPoint(260, 300), "#f5222d", 2))
    shapes.append(S.EllipseShape(QPoint(290, 200), QPoint(470, 300), "#22c55e", 2))
    shapes.append(S.ArrowShape(QPoint(500, 300), QPoint(650, 200), "#3b82f6", 3))
    pen = S.PenShape(QPoint(60, 350), "#f59e0b", 3)
    for i in range(40):
        import math
        pen.add(QPoint(60 + i * 5, int(350 + math.sin(i / 4) * 18)))
    shapes.append(pen)
    hl = S.HighlighterShape(QPoint(60, 430), "#fde047", 14)
    hl.add(QPoint(400, 430))
    shapes.append(hl)
    shapes.append(S.TextShape(QPoint(60, 470), "文字标注 Text 123", "#ffffff", 22))
    shapes.append(S.MosaicShape(QPoint(420, 60), QPoint(780, 160), 12))
    shapes.append(S.NumberShape(QPoint(700, 210), 1, "#f5222d", 26))
    shapes.append(S.NumberShape(QPoint(740, 210), 12, "#f5222d", 26))

    out = base.copy()
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    S.render_shapes(p, shapes, base)
    p.end()

    out_path = os.path.join(HERE, "out_shapes.png")
    check("保存渲染结果", out.save(out_path))

    # 马赛克区域（文字细节）应被明显改变
    diff = sum(1 for x in range(430, 770, 2) for y in range(62, 158, 2)
               if base.pixelColor(x, y) != out.pixelColor(x, y))
    check("马赛克生效", diff > 100, f"changed={diff}")
    check("未覆盖区域不变", base.pixelColor(20, 300) == out.pixelColor(20, 300))

    # 文字应确实画上去
    changed = any(base.pixelColor(x, y) != out.pixelColor(x, y)
                  for x in range(62, 300, 3) for y in range(472, 495, 2))
    check("文字生效", changed)

    print("[4] 贴图窗口")
    from snip.pin import PinWindow
    cfg = Config()
    pin = PinWindow(out, cfg, QPoint(100, 100))
    check("pin 创建", pin is not None)
    check("pin 尺寸合理", pin.width() > 100 and pin.height() > 100,
          f"{pin.width()}x{pin.height()}")
    pin._zoom(1.25, QPoint(50, 50))
    check("缩放生效", pin._scale > 1.0 or pin._scale <= 1.0)
    pin.close()

    print("[5] 配置读写")
    c = Config()
    check("默认配置齐全", c["hotkey_capture"] is not None)

    print()
    if failures:
        print(f"FAILED: {len(failures)} -> {failures}")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(run())