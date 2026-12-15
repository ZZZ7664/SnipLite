"""内置 SVG 图标，全部程序内渲染，不依赖任何外部图片资源。"""
from __future__ import annotations

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_HEAD = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '

# 每个图标都是不含 stroke 颜色的骨架，渲染时替换 currentColor
SVGS: dict[str, str] = {
    "rect": _HEAD + 'stroke="currentColor" stroke-width="1.8" stroke-linejoin="round">'
            '<rect x="3.5" y="4.5" width="17" height="15" rx="1.5"/></svg>',
    "ellipse": _HEAD + 'stroke="currentColor" stroke-width="1.8">'
               '<ellipse cx="12" cy="12" rx="8.5" ry="7"/></svg>',
    "arrow": _HEAD + 'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
             'stroke-linejoin="round"><path d="M4 19 L19 5"/><path d="M11 5 h8 v8"/></svg>',
    "pen": _HEAD + 'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
           'stroke-linejoin="round">'
           '<path d="M3.5 17.5c2.5 0 3-3 5.5-3s3 3 5.5 3 2.5-4 5.5-4"/>'
           '<circle cx="3.9" cy="17.5" r="1.1" fill="currentColor" stroke="none"/></svg>',
    "highlight": _HEAD + 'stroke="currentColor" stroke-width="2.4" stroke-linecap="round">'
                 '<path d="M4 15.5 L15.5 4"/><path d="M8 19.5 L19.5 8" opacity="0.45"/></svg>',
    "text": _HEAD + 'stroke="currentColor" stroke-width="1.8" stroke-linecap="round">'
            '<path d="M5 5.5h14"/><path d="M12 5.5v13.5"/><path d="M8.5 19h7"/></svg>',
    "mosaic": _HEAD + 'stroke="currentColor" stroke-width="1.6">'
              '<rect x="3.5" y="3.5" width="7" height="7" rx="1"/><rect x="13.5" y="3.5" width="7" height="7" rx="1"/>'
              '<rect x="3.5" y="13.5" width="7" height="7" rx="1"/>'
              '<rect x="13.5" y="13.5" width="7" height="7" rx="1" opacity="0.45"/></svg>',
    "number": _HEAD + 'stroke="currentColor" stroke-width="1.7">'
              '<circle cx="12" cy="12" r="8.5"/>'
              '<path d="M11 8.6 L12.6 7.8 V16" stroke-linecap="round"/></svg>',
    "undo": _HEAD + 'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
            'stroke-linejoin="round"><path d="M9 7 L4.5 11.5 L9 16"/>'
            '<path d="M4.5 11.5h9a5.5 5.5 0 0 1 0 11h-2"/></svg>',
    "redo": _HEAD + 'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
            'stroke-linejoin="round"><path d="M15 7 L19.5 11.5 L15 16"/>'
            '<path d="M19.5 11.5h-9a5.5 5.5 0 0 0 0 11h2"/></svg>',
    "copy": _HEAD + 'stroke="currentColor" stroke-width="1.7" stroke-linejoin="round">'
            '<rect x="8.5" y="8.5" width="11" height="11" rx="1.8"/>'
            '<path d="M15.5 8.5V6.2A1.7 1.7 0 0 0 13.8 4.5H6.2A1.7 1.7 0 0 0 4.5 6.2v7.6A1.7 1.7 0 0 0 6.2 15.5h2.3"/></svg>',
    "save": _HEAD + 'stroke="currentColor" stroke-width="1.7" stroke-linejoin="round">'
            '<path d="M4.5 6.2A1.7 1.7 0 0 1 6.2 4.5h9.3l4 4v9.3a1.7 1.7 0 0 1-1.7 1.7H6.2a1.7 1.7 0 0 1-1.7-1.7z"/>'
            '<path d="M8 4.5v5h7v-5"/><path d="M7.5 19.5v-5.2h9v5.2"/></svg>',
    "pin": _HEAD + 'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" '
           'stroke-linejoin="round"><path d="M9 3.5h6l-.8 4.2 3.3 3.1H6.5l3.3-3.1z"/>'
           '<path d="M12 10.8V20"/></svg>',
    "close": _HEAD + 'stroke="currentColor" stroke-width="1.9" stroke-linecap="round">'
             '<path d="M6 6 L18 18"/><path d="M18 6 L6 18"/></svg>',
    "delay": _HEAD + 'stroke="currentColor" stroke-width="1.7" stroke-linecap="round">'
             '<circle cx="12" cy="12" r="8.2"/><path d="M12 7.5V12l3.2 2"/></svg>',
    "pinwin": _HEAD + 'stroke="currentColor" stroke-width="1.7" stroke-linejoin="round">'
              '<rect x="3.5" y="5.5" width="12" height="9" rx="1.5"/>'
              '<rect x="8.5" y="9.5" width="12" height="9" rx="1.5"/></svg>',
    "tray": _HEAD + 'stroke="currentColor" stroke-width="1.6" stroke-linejoin="round">'
            '<rect x="3" y="5" width="18" height="14" rx="2.4"/>'
            '<path d="M6.5 9.5h6.5"/><path d="M6.5 13h9"/><path d="M6.5 16.5h4"/></svg>',
    "ocr": _HEAD + 'stroke="currentColor" stroke-width="1.6" stroke-linecap="round">'
           '<path d="M4 8.5V5.5h3"/><path d="M20 8.5V5.5h-3"/>'
           '<path d="M4 15.5v3h3"/><path d="M20 15.5v3h-3"/>'
           '<path d="M8.5 10h7"/><path d="M8.5 13h7"/><path d="M8.5 16h4"/></svg>',
    "control": _HEAD + 'stroke="currentColor" stroke-width="1.6" stroke-linejoin="round">'
               '<rect x="3.5" y="3.5" width="17" height="17" rx="2" stroke-dasharray="3 2.4"/>'
               '<path d="M9 9l7.5 3.2-3.2 1-1 3.2z" fill="currentColor" stroke="none"/></svg>',
}


def svg_icon(name: str, color: str = "#e8e8e8", size: int = 20) -> QIcon:
    svg = SVGS.get(name)
    if not svg:
        return QIcon()
    return icon_from_svg(svg, color, size)


def icon_from_svg(svg: str, color: str = "#e8e8e8", size: int = 20) -> QIcon:
    data = QByteArray(svg.replace("currentColor", color).encode("utf-8"))
    renderer = QSvgRenderer(data)
    dpr = 2
    pm = QPixmap(size * dpr, size * dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(p)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return QIcon(pm)


def app_icon(size: int = 64) -> QIcon:
    """程序主图标：红底相机取景框。"""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QPen, QBrush

    dpr = 2
    pm = QPixmap(size * dpr, size * dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.scale(dpr, dpr)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(QColor("#e8443a")))
    p.drawRoundedRect(QRectF(2, 2, size - 4, size - 4), size * 0.24, size * 0.24)
    pen = QPen(QColor("#ffffff"), max(1.6, size * 0.055))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    m = size * 0.26
    w = size - 2 * m
    p.drawRect(QRectF(m, m, w, w))
    pen2 = QPen(QColor("#ffffff"), max(1.2, size * 0.04))
    p.setPen(pen2)
    a = size * 0.12
    for (cx, cy, dx, dy) in (
        (m, m, 1, 1), (m + w, m, -1, 1), (m, m + w, 1, -1), (m + w, m + w, -1, -1)
    ):
        p.drawLine(cx, cy, cx + dx * a, cy)
        p.drawLine(cx, cy, cx, cy + dy * a)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return QIcon(pm)