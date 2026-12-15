"""标注图形：矩形、椭圆、箭头、画笔、荧光笔、文字、马赛克、序号。

约定：所有坐标均为遮罩窗口的逻辑坐标；底层截图 base 可能是带
devicePixelRatio 的物理像素图，取像素时需要自行换算。
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)


class Shape:
    kind = "shape"
    editable = False

    def __init__(self, color: str = "#f5222d", width: int = 2) -> None:
        self.color = QColor(color)
        self.width = width

    def paint(self, p: QPainter, base: QImage) -> None:  # pragma: no cover
        raise NotImplementedError

    def bounds(self) -> QRect:
        return QRect()

    def hit(self, pt: QPoint, tol: int = 6) -> bool:
        return self.bounds().adjusted(-tol, -tol, tol, tol).contains(pt)


class RectShape(Shape):
    kind = "rect"

    def __init__(self, p1: QPoint, p2: QPoint, color: str, width: int) -> None:
        super().__init__(color, width)
        self.p1, self.p2 = QPoint(p1), QPoint(p2)

    def rect(self) -> QRect:
        return QRect(self.p1, self.p2).normalized()

    def bounds(self) -> QRect:
        return self.rect()

    def paint(self, p: QPainter, base: QImage) -> None:
        r = QRectF(self.rect())
        if r.width() < 1 or r.height() < 1:
            return
        pen = QPen(self.color, self.width)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(r)


class EllipseShape(Shape):
    kind = "ellipse"

    def __init__(self, p1: QPoint, p2: QPoint, color: str, width: int) -> None:
        super().__init__(color, width)
        self.p1, self.p2 = QPoint(p1), QPoint(p2)

    def rect(self) -> QRect:
        return QRect(self.p1, self.p2).normalized()

    def bounds(self) -> QRect:
        return self.rect()

    def paint(self, p: QPainter, base: QImage) -> None:
        r = QRectF(self.rect())
        if r.width() < 1 or r.height() < 1:
            return
        p.setPen(QPen(self.color, self.width))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(r)


class ArrowShape(Shape):
    kind = "arrow"

    def __init__(self, p1: QPoint, p2: QPoint, color: str, width: int) -> None:
        super().__init__(color, width)
        self.p1, self.p2 = QPoint(p1), QPoint(p2)

    def bounds(self) -> QRect:
        return QRect(self.p1, self.p2).normalized().adjusted(-8, -8, 8, 8)

    def paint(self, p: QPainter, base: QImage) -> None:
        a = QPointF(self.p1)
        b = QPointF(self.p2)
        dx, dy = b.x() - a.x(), b.y() - a.y()
        length = math.hypot(dx, dy)
        if length < 2:
            return
        head = min(max(12.0, self.width * 5.0), length * 0.55)
        angle = math.atan2(dy, dx)
        # 线身缩短到箭头根部，避免穿过箭头
        shaft_end = QPointF(b.x() - math.cos(angle) * head * 0.85,
                            b.y() - math.sin(angle) * head * 0.85)
        pen = QPen(self.color, self.width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(a, shaft_end)

        left = QPointF(b.x() - math.cos(angle - 0.42) * head,
                       b.y() - math.sin(angle - 0.42) * head)
        right = QPointF(b.x() - math.cos(angle + 0.42) * head,
                        b.y() - math.sin(angle + 0.42) * head)
        poly = QPolygonF([b, left, right])
        p.setBrush(QBrush(self.color))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon(poly)


class PenShape(Shape):
    kind = "pen"

    def __init__(self, start: QPoint, color: str, width: int, smooth: bool = True) -> None:
        super().__init__(color, width)
        self.points: list[QPointF] = [QPointF(start)]
        self.smooth = smooth

    def add(self, pt: QPoint) -> None:
        f = QPointF(pt)
        if self.points and (f - self.points[-1]).manhattanLength() < 1.2:
            return
        self.points.append(f)

    def bounds(self) -> QRect:
        if not self.points:
            return QRect()
        xs = [p.x() for p in self.points]
        ys = [p.y() for p in self.points]
        return QRect(int(min(xs)), int(min(ys)),
                     int(max(xs) - min(xs)) + 1, int(max(ys) - min(ys)) + 1)

    def paint(self, p: QPainter, base: QImage) -> None:
        if len(self.points) < 2:
            if self.points:
                p.setPen(QPen(self.color, self.width, Qt.PenStyle.SolidLine,
                              Qt.PenCapStyle.RoundCap))
                p.drawPoint(self.points[0])
            return
        pen = QPen(self.color, self.width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if not self.smooth or len(self.points) < 4:
            p.drawPolyline(QPolygonF(self.points))
            return
        path = QPainterPath(self.points[0])
        pts = self.points
        for i in range(1, len(pts) - 1):
            mid = QPointF((pts[i].x() + pts[i + 1].x()) / 2,
                          (pts[i].y() + pts[i + 1].y()) / 2)
            path.quadTo(pts[i], mid)
        path.lineTo(pts[-1])
        p.drawPath(path)


class HighlighterShape(PenShape):
    kind = "highlight"

    def __init__(self, start: QPoint, color: str, width: int) -> None:
        super().__init__(start, color, width, smooth=True)
        c = QColor(color)
        c.setAlpha(110)
        self.color = c


class TextShape(Shape):
    kind = "text"

    def __init__(self, pos: QPoint, text: str, color: str, font_size: int) -> None:
        super().__init__(color, 1)
        self.pos = QPoint(pos)
        self.text = text
        self.font_size = font_size

    def font(self) -> QFont:
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(max(8, int(self.font_size)))
        return f

    def bounds(self) -> QRect:
        f = self.font()
        from PySide6.QtGui import QFontMetrics
        fm = QFontMetrics(f)
        lines = self.text.split("\n") if self.text else [""]
        w = max(fm.horizontalAdvance(l) for l in lines)
        h = fm.lineSpacing() * len(lines)
        return QRect(self.pos.x(), self.pos.y(), max(w, 4), max(h, 4))

    def paint(self, p: QPainter, base: QImage) -> None:
        if not self.text:
            return
        f = self.font()
        p.setFont(f)
        p.setPen(QPen(self.color))
        p.setBrush(Qt.BrushStyle.NoBrush)
        # 让文字基线与点击点对齐，视觉上更接近“点在文字左上角”
        from PySide6.QtGui import QFontMetrics
        fm = QFontMetrics(f)
        y = self.pos.y() + fm.ascent()
        for line in self.text.split("\n"):
            p.drawText(QPointF(self.pos.x(), y), line)
            y += fm.lineSpacing()


class MosaicShape(Shape):
    kind = "mosaic"

    def __init__(self, p1: QPoint, p2: QPoint, block: int = 12) -> None:
        super().__init__("#000000", 1)
        self.p1, self.p2 = QPoint(p1), QPoint(p2)
        self.block = max(2, block)

    def rect(self) -> QRect:
        return QRect(self.p1, self.p2).normalized()

    def bounds(self) -> QRect:
        return self.rect()

    def paint(self, p: QPainter, base: QImage) -> None:
        r = self.rect()
        if r.width() < 1 or r.height() < 1 or base is None or base.isNull():
            return
        dpr = base.devicePixelRatio() or 1.0
        src = QRect(
            int(round(r.x() * dpr)), int(round(r.y() * dpr)),
            max(1, int(round(r.width() * dpr))), max(1, int(round(r.height() * dpr))),
        )
        src = src.intersected(QRect(0, 0, base.width(), base.height()))
        if src.isEmpty():
            return
        block_px = max(2, int(round(self.block * dpr)))
        tw = max(1, src.width() // block_px)
        th = max(1, src.height() // block_px)
        small = base.copy(src).scaled(
            tw, th, Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        small.setDevicePixelRatio(1.0)
        old = p.renderHints()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.drawImage(QRectF(r), small)
        p.setRenderHints(old)


class NumberShape(Shape):
    kind = "number"

    def __init__(self, center: QPoint, number: int, color: str, font_size: int) -> None:
        super().__init__(color, 1)
        self.center = QPoint(center)
        self.number = number
        self.font_size = font_size
        self.radius = max(11, int(font_size * 0.82))

    def bounds(self) -> QRect:
        r = self.radius
        return QRect(self.center.x() - r, self.center.y() - r, r * 2, r * 2)

    def paint(self, p: QPainter, base: QImage) -> None:
        r = self.radius
        c = self.center
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(self.color))
        p.drawEllipse(QPointF(c), r, r)
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(max(9, int(r * 1.25)))
        f.setBold(True)
        p.setFont(f)
        p.setPen(QPen(QColor("#ffffff")))
        p.drawText(QRectF(c.x() - r, c.y() - r, r * 2, r * 2),
                   int(Qt.AlignmentFlag.AlignCenter), str(self.number))


TOOL_CLASS = {
    "rect": RectShape,
    "ellipse": EllipseShape,
    "arrow": ArrowShape,
    "pen": PenShape,
    "highlight": HighlighterShape,
    "mosaic": MosaicShape,
}


def render_shapes(painter: QPainter, shapes: list[Shape], base: QImage) -> None:
    for s in shapes:
        painter.save()
        try:
            s.paint(painter, base)
        except Exception:
            pass
        painter.restore()