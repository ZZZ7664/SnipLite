"""截图遮罩窗口：全屏取景、选区调整、放大镜、工具栏、标注绘制、控件拾取。"""
from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes
from datetime import datetime

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QImage,
    QKeyEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QColorDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QToolButton,
    QWidget,
)

from .config import Config, ensure_save_dir
from . import uia
from .hooks import GlobalHooks, VK_ESCAPE, VK_RETURN
from .icons import SVGS, icon_from_svg
from .shapes import (
    MosaicShape,
    NumberShape,
    PenShape,
    Shape,
    TextShape,
    TOOL_CLASS,
    render_shapes,
)

ACCENT = "#e8443a"
HANDLE_SIZE = 6
TOOL_DEFS = [
    ("rect", "矩形"),
    ("ellipse", "椭圆"),
    ("arrow", "箭头"),
    ("pen", "画笔"),
    ("highlight", "荧光笔"),
    ("text", "文字"),
    ("mosaic", "马赛克"),
    ("number", "序号"),
]
TAIL_DEFS = [
    ("ocr", "识别文字  Ctrl+O"),
    ("close", "取消  Esc"),
    ("save", "保存  Ctrl+S"),
    ("pin", "贴图  F3"),
    ("copy", "复制  Ctrl+C / 双击"),
]

TOOL_KEYS = {
    "R": "rect", "E": "ellipse", "A": "arrow", "P": "pen",
    "H": "highlight", "T": "text", "M": "mosaic", "N": "number",
}


def grab_virtual_desktop() -> tuple[QImage, QRect, float]:
    """抓取整个虚拟桌面，返回 (物理像素图像, 逻辑桌面矩形, dpr)。"""
    screens = QGuiApplication.screens()
    if not screens:
        return QImage(), QRect(), 1.0
    rect = QRect()
    for s in screens:
        rect = s.geometry() if rect.isNull() else rect.united(s.geometry())
    dpr = 1.0
    for s in screens:
        dpr = max(dpr, float(s.devicePixelRatio()))
    dpr = max(1.0, dpr)
    w = max(1, int(round(rect.width() * dpr)))
    h = max(1, int(round(rect.height() * dpr)))
    canvas = QImage(w, h, QImage.Format.Format_RGB32)
    canvas.fill(QColor("#000000"))
    p = QPainter(canvas)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    for s in screens:
        pm = s.grabWindow(0)
        if pm.isNull():
            continue
        g = s.geometry()
        target = QRectF(
            (g.x() - rect.x()) * dpr, (g.y() - rect.y()) * dpr,
            g.width() * dpr, g.height() * dpr,
        )
        p.drawPixmap(target, pm, QRectF(pm.rect()))
    p.end()
    # 供 MosaicShape 读取像素比例；绘制阶段已结束，不影响坐标
    canvas.setDevicePixelRatio(dpr)
    return canvas, rect, dpr


class CaptureBar(QFrame):
    """截图工具条。"""

    triggered = Signal(str)

    def __init__(self, color: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("bar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(
            """
            QFrame#bar {
                background: #2b2b2b;
                border: 1px solid #4d4d4d;
                border-radius: 8px;
            }
            QToolButton {
                border: none;
                border-radius: 5px;
                padding: 2px;
                background: transparent;
            }
            QToolButton:hover { background: #474747; }
            QToolButton:checked { background: #e8443a; }
            QFrame#sep { background: #4d4d4d; max-width: 1px; }
            """
        )
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(1)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._tool_buttons: dict[str, QToolButton] = {}
        self._color = color

        for name, tip in TOOL_DEFS:
            btn = self._make_button(name, tip)
            btn.setCheckable(True)
            self._group.addButton(btn)
            self._tool_buttons[name] = btn
            lay.addWidget(btn)

        self._color_btn = QToolButton(self)
        self._color_btn.setToolTip("颜色")
        self._color_btn.setFixedSize(30, 30)
        self._color_btn.clicked.connect(self._pick_color)
        lay.addWidget(self._color_btn)
        self._refresh_color_button()

        lay.addWidget(self._separator())
        for name, tip in (("undo", "撤销  Ctrl+Z"), ("redo", "重做  Ctrl+Y")):
            btn = self._make_button(name, tip)
            self._tool_buttons[name] = btn
            lay.addWidget(btn)
        lay.addWidget(self._separator())
        for name, tip in TAIL_DEFS:
            lay.addWidget(self._make_button(name, tip))

        self._tool_buttons["undo"].clicked.connect(lambda: self.triggered.emit("undo"))
        self._tool_buttons["redo"].clicked.connect(lambda: self.triggered.emit("redo"))

    def _make_button(self, name: str, tip: str) -> QToolButton:
        btn = QToolButton(self)
        btn.setToolTip(tip)
        btn.setFixedSize(30, 30)
        btn.setIconSize(self._icon_size())
        btn.setIcon(icon_from_svg(SVGS[name], "#dcdcdc", 20))
        btn.clicked.connect(lambda: self.triggered.emit(name))
        return btn

    @staticmethod
    def _icon_size():
        from PySide6.QtCore import QSize
        return QSize(18, 18)

    def _separator(self) -> QFrame:
        f = QFrame(self)
        f.setObjectName("sep")
        f.setFixedWidth(1)
        f.setFixedHeight(20)
        return f

    def _refresh_color_button(self) -> None:
        from PySide6.QtCore import QSize
        pm = QPixmap(36, 36)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setBrush(QColor(self._color))
        p.setPen(QPen(QColor("#f2f2f2"), 3))
        p.drawEllipse(QRectF(5, 5, 26, 26))
        p.end()
        pm.setDevicePixelRatio(2)
        from PySide6.QtGui import QIcon
        self._color_btn.setIcon(QIcon(pm))
        self._color_btn.setIconSize(QSize(18, 18))

    def _pick_color(self) -> None:
        # 遮罩窗口是置顶的，颜色对话框必须同样置顶，否则会被挡住
        dlg = QColorDialog(QColor(self._color), self.window())
        dlg.setWindowTitle("选择标注颜色")
        dlg.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
        dlg.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        dlg.setStyleSheet(
            "QColorDialog { background:#2b2b2b; }"
            "QLabel { color:#e8e8e8; }"
            "QPushButton { background:#3a3a3a; color:#e8e8e8; border:1px solid #505050;"
            " border-radius:5px; padding:4px 14px; }"
            "QPushButton:hover { background:#474747; }"
        )
        if dlg.exec() == QColorDialog.DialogCode.Accepted:
            c = dlg.currentColor()
            if c.isValid():
                self._color = c.name()
                self._refresh_color_button()
                self.triggered.emit("color_changed")

    def color(self) -> str:
        return self._color

    def set_tool(self, tool: str | None) -> None:
        for name, btn in self._tool_buttons.items():
            btn.setChecked(name == tool)
        if tool is None:
            self._group.setExclusive(False)
            for btn in self._group.buttons():
                btn.setChecked(False)
            self._group.setExclusive(True)


class CaptureOverlay(QWidget):
    """全屏截图遮罩。finished 信号携带 (QImage, 动作)。"""

    finished = Signal(object, str)

    def __init__(self, base: QImage, rect: QRect, cfg: Config, dpr: float = 1.0) -> None:
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setMouseTracking(True)
        self.setGeometry(rect)
        self.setCursor(Qt.CursorShape.CrossCursor)

        self._cfg = cfg
        self._base = base
        self._dpr = dpr or 1.0
        self._rect = rect
        self._dark = self._make_dark(base, int(cfg["mask_alpha"]))
        # QPixmap 在 Windows 上是原生位图，逐帧绘制比 QImage 快一个量级
        self._base_pm = QPixmap.fromImage(base)
        self._dark_pm = QPixmap.fromImage(self._dark)

        self._state = "idle"
        self._start = QPoint()
        self._cur = QPoint()
        self._sel = QRect()
        self._cursor_pos = QPoint(-100, -100)
        # 光标在截图中的物理像素位置（150% 等缩放下，整数逻辑坐标会丢精度）
        self._cursor_phys = QPoint(-1, -1)

        self._shapes: list[Shape] = []
        self._redo: list[Shape] = []
        self._current: Shape | None = None
        self._tool: str | None = None
        self._number_counter = 0
        self._resize_mode: str | None = None
        self._drag_origin = QPoint()
        self._sel_origin = QRect()

        self._editor: QLineEdit | None = None
        self._editor_pos = QPoint()
        self._last_global = QRect()

        # 左下角快捷键提示：鼠标压上去就藏起来，避免挡住选区
        self._hint_rect = QRect()
        self._hint_hidden = False

        # 取色器：RGB/HEX 显示格式、选区状态下切换格式的顶部浮层
        self._color_format = "rgb"
        self._color_osd = ""
        self._color_osd_seq = 0

        # 控件模式（Tab 切换）：高亮与查询交给 control_overlay.ControlOverlay
        self._ctrl_mode = False
        self._ctrl_overlay = None
        self._ctrl_hint = ""
        self._hint_ts = 0.0
        self._right_pending = False

        self.bar = CaptureBar(str(cfg["default_color"]), self)
        self.bar.hide()
        self.bar.triggered.connect(self._on_bar)

    # ---------- 生命周期 ----------

    def start(self) -> None:
        QApplication.processEvents()
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.FocusReason.MouseFocusReason)

    def _make_dark(self, base: QImage, alpha: int) -> QImage:
        dark = base.copy()
        p = QPainter(dark)
        p.fillRect(dark.rect(), QColor(0, 0, 0, max(0, min(255, alpha))))
        p.end()
        return dark

    # ---------- 控件模式 ----------

    def toggle_control_mode(self) -> None:
        """Tab：在普通选区和控件识别之间切换。"""
        if self._ctrl_mode:
            self._exit_control_mode()
        else:
            self._enter_control_mode()

    def _enter_control_mode(self) -> None:
        if not uia.available():
            self._ctrl_hint = f"控件识别不可用：{uia.last_error() or '未知原因'}"
            self._hint_ts = time.monotonic()
            self.update()
            QTimer.singleShot(2200, self._clear_ctrl_hint)
            return
        if self._editor is not None:
            self._close_editor()
        from .control_overlay import ControlOverlay

        self._ctrl_mode = True
        self._ctrl_hint = ""
        # 工具条是独立置顶小窗，遮罩隐藏后它可能残留在屏幕上，先挪到屏幕外
        self.bar.hide()
        self.bar.move(-20000, -20000)

        # 遮罩是不透明窗口，会挡住 UIA，控件模式下临时让位给高亮层
        self.hide()
        co = ControlOverlay(self._base_pm, self._dark_pm, self._rect, self._dpr)
        co.picked.connect(self._on_ctrl_picked)
        co.dismissed.connect(self._on_ctrl_dismissed)
        co.canceled.connect(self._on_ctrl_canceled)
        co.select_all.connect(self._on_ctrl_select_all)
        self._ctrl_overlay = co
        co.start()

    def _exit_control_mode(self) -> None:
        if not self._ctrl_mode:
            return
        self._ctrl_mode = False
        co, self._ctrl_overlay = self._ctrl_overlay, None
        if co is not None:
            try:
                co.picked.disconnect()
            except Exception:
                pass
            try:
                co.dismissed.disconnect()
            except Exception:
                pass
            try:
                co.close()
            except Exception:
                pass
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self.setCursor(Qt.CursorShape.CrossCursor)
        if self._state == "ready":
            self._position_bar()
            self.bar.show()
            self.bar.raise_()
        self.update()

    def _on_ctrl_picked(self, r: QRect) -> None:
        """控件高亮层选中了某块控件：关掉它，把这块区域变成截图选区。"""
        self._ctrl_mode = False
        co, self._ctrl_overlay = self._ctrl_overlay, None
        if co is not None:
            try:
                co.close()
            except Exception:
                pass
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        if r.isEmpty():
            return
        self._sel = r.intersected(QRect(0, 0, self.width(), self.height()))
        self._state = "ready"
        self._shapes.clear()
        self._redo.clear()
        self._current = None
        self._number_counter = 0
        self._position_bar()
        self.bar.show()
        self.bar.raise_()
        self.update()

    def _on_ctrl_dismissed(self) -> None:
        """Tab 从控件模式退回选区模式。"""
        self._exit_control_mode()

    def _on_ctrl_canceled(self) -> None:
        """控件模式下 Esc：直接退出整个截图。"""
        self._ctrl_mode = False
        self._ctrl_overlay = None
        self._cancel()

    def _on_ctrl_select_all(self) -> None:
        """控件模式下 Ctrl+A：退回选区模式并选中整屏。"""
        self._ctrl_mode = False
        self._ctrl_overlay = None
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self._sel = QRect(0, 0, self.width(), self.height())
        self._state = "ready"
        self._position_bar()
        self.bar.show()
        self.bar.raise_()
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.update()

    def _clear_ctrl_hint(self) -> None:
        if time.monotonic() - self._hint_ts > 1.6:
            self._ctrl_hint = ""
            self.update()

    # ---------- 绘制 ----------

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        full = QRectF(0, 0, self.width(), self.height())

        if self._state == "idle":
            p.drawPixmap(full, self._dark_pm, QRectF(self._dark_pm.rect()))
            self._draw_magnifier(p, self._cursor_pos)
            self._draw_help(p)
            self._draw_color_osd(p)
            return

        sel = self._current_sel()
        # 暗层
        p.drawPixmap(full, self._dark_pm, QRectF(self._dark_pm.rect()))
        if not sel.isEmpty():
            # 选区还原成原图
            src = QRectF(sel.x() * self._dpr, sel.y() * self._dpr,
                         sel.width() * self._dpr, sel.height() * self._dpr)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
            p.drawPixmap(QRectF(sel), self._base_pm, src)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        # 标注（窗口坐标系本身就是逻辑坐标，不能再乘 dpr）
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        render_shapes(p, self._shapes, self._base)
        if self._current is not None:
            try:
                self._current.paint(p, self._base)
            except Exception:
                pass
        p.restore()

        if not sel.isEmpty():
            self._draw_selection_frame(p, sel)
            self._draw_size_hint(p, sel)
            if self._state == "selecting":
                self._draw_magnifier(p, self._cursor_pos)
        self._draw_help(p)
        self._draw_color_osd(p)

    def _help_rows(self) -> list[tuple[str, str]]:
        """左下角提示的内容：键位 + 说明，按当前状态裁剪。"""
        rows = [("拖动", "选择截图区域"), ("Tab", "控件识别")]
        if self._state in ("idle", "selecting", "ready"):
            rows += [("C", "复制鼠标处颜色并退出")]
        if self._state in ("idle", "selecting"):
            rows += [
                ("Shift", "切换 RGB/HEX"),
                ("方向键", "移动鼠标，Shift 步进 10px"),
            ]
        if self._state in ("ready", "selecting"):
            rows += [
                ("Ctrl+A", "整屏作为选区"),
                ("Enter", "复制并退出"),
                ("Ctrl+S T O", "保存 / 贴图 / 识别文字"),
            ]
            if self._state == "ready":
                rows += [("方向键", "微调选区，Shift 步进 10px")]
            else:
                rows += [("方向键", "移动鼠标/选区终点，Shift 10px")]
        rows += [
            ("R E A P H T M N", "矩形 椭圆 箭头 画笔 荧光笔 文字 马赛克 序号"),
            ("Ctrl+Z", "撤销上一笔，Ctrl+Y 重做"),
            ("Esc", "退出截图"),
        ]
        return rows

    def _draw_help(self, p: QPainter) -> None:
        if self._hint_hidden:
            return  # 位置留着，鼠标离开后还要靠它判断
        rows = self._help_rows()
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(12)
        key_f = QFont("Consolas")
        key_f.setPixelSize(12)
        fm = QFontMetrics(f)
        kfm = QFontMetrics(key_f)

        pad, gap, line_h = 10, 10, 19
        key_w = max(kfm.horizontalAdvance(k) for k, _ in rows) + 12
        text_w = max(fm.horizontalAdvance(d) for _, d in rows)
        w = pad * 2 + key_w + gap + text_w
        h = pad * 2 + line_h * len(rows)
        x = 10
        y = self.height() - h - 10
        if x + w > self.width() or y < 4:
            self._hint_rect = QRect()
            return
        self._hint_rect = QRect(x, y, w, h)

        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(24, 24, 24, 205))
        p.drawRoundedRect(QRectF(x, y, w, h), 6, 6)
        for i, (key, desc) in enumerate(rows):
            cy = y + pad + i * line_h
            row_w = kfm.horizontalAdvance(key) + 12
            kr = QRectF(x + pad, cy + 1, row_w, line_h - 4)
            p.setBrush(QColor(58, 58, 62, 235))
            p.drawRoundedRect(kr, 3, 3)
            p.setFont(key_f)
            p.setPen(QColor("#f2f2f2"))
            p.drawText(kr, int(Qt.AlignmentFlag.AlignCenter), key)
            p.setFont(f)
            p.setPen(QColor("#c8c8c8"))
            p.drawText(QRectF(x + pad + key_w + gap, cy, text_w + 6, line_h),
                       int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                       desc)
        p.restore()

    def _draw_selection_frame(self, p: QPainter, sel: QRect) -> None:
        pen = QPen(QColor(ACCENT), 1)
        pen.setStyle(Qt.PenStyle.SolidLine)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(sel).adjusted(-0.5, -0.5, 0.5, 0.5))
        if self._state != "ready":
            return
        # 八个调整手柄
        p.setPen(QPen(QColor("#ffffff"), 1))
        p.setBrush(QColor(ACCENT))
        for pt in self._handle_points(sel):
            p.drawRect(QRectF(pt.x() - HANDLE_SIZE / 2, pt.y() - HANDLE_SIZE / 2,
                              HANDLE_SIZE, HANDLE_SIZE))

    def _handle_points(self, sel: QRect) -> list[QPoint]:
        x1, y1, x2, y2 = sel.left(), sel.top(), sel.right(), sel.bottom()
        cx, cy = sel.center().x(), sel.center().y()
        return [
            QPoint(x1, y1), QPoint(cx, y1), QPoint(x2, y1),
            QPoint(x1, cy), QPoint(x2, cy),
            QPoint(x1, y2), QPoint(cx, y2), QPoint(x2, y2),
        ]

    def _draw_size_hint(self, p: QPainter, sel: QRect) -> None:
        text = f"{sel.width()} × {sel.height()}"
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(13)
        p.setFont(f)
        fm = QFontMetrics(f)
        w = fm.horizontalAdvance(text) + 18
        h = fm.height() + 8
        x = sel.left()
        y = sel.top() - h - 6
        if y < 2:
            y = sel.top() + 8
        if x + w > self.width():
            x = self.width() - w - 2
        x = max(2, x)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 190))
        p.drawRoundedRect(QRectF(x, y, w, h), 4, 4)
        p.setPen(QColor("#f5f5f5"))
        p.drawText(QRectF(x, y, w, h), int(Qt.AlignmentFlag.AlignCenter), text)

    def _cursor_physical(self, pos) -> QPoint:
        """逻辑坐标（可为浮点 QPointF）对应的物理像素（四舍五入并夹到图像范围）。"""
        x = max(0, min(self._base.width() - 1, round(pos.x() * self._dpr)))
        y = max(0, min(self._base.height() - 1, round(pos.y() * self._dpr)))
        return QPoint(x, y)

    def _current_phys(self) -> QPoint:
        """当前光标的物理像素位置；尚未记录时由逻辑坐标换算。"""
        if self._cursor_phys.x() >= 0 and self._cursor_phys.y() >= 0:
            return self._cursor_phys
        return self._cursor_physical(self._cursor_pos)

    def _pixel_at_phys(self, phys: QPoint) -> QColor:
        """取物理像素坐标处的颜色（自动夹到图像范围）。"""
        x = max(0, min(self._base.width() - 1, phys.x()))
        y = max(0, min(self._base.height() - 1, phys.y()))
        return QColor(self._base.pixel(x, y))

    def _pixel_at(self, pos: QPoint) -> QColor:
        """取逻辑坐标 pos 处的屏幕像素颜色（自动处理 DPR 与越界）。"""
        return self._pixel_at_phys(self._cursor_physical(pos))

    def _format_color(self, col: QColor) -> str:
        if self._color_format == "hex":
            return f"#{col.red():02X}{col.green():02X}{col.blue():02X}"
        return f"{col.red()}, {col.green()}, {col.blue()}"

    def _copy_picked_color(self) -> bool:
        """C：把当前鼠标处颜色按当前格式复制到剪贴板。成功返回 True。"""
        if self._cursor_pos.x() < 0 or self._cursor_pos.y() < 0:
            return False
        phys = self._current_phys()
        QApplication.clipboard().setText(
            self._format_color(self._pixel_at_phys(phys)))
        return True

    def _toggle_color_format(self) -> None:
        """Shift：RGB/HEX 切换。选区已完成时放大镜隐藏，用顶部浮层反馈。"""
        self._color_format = "hex" if self._color_format == "rgb" else "rgb"
        if self._state == "ready":
            self._show_color_osd()
        else:
            self.update()

    def _show_color_osd(self) -> None:
        text = f"颜色格式：{self._color_format.upper()}"
        if self._cursor_pos.x() >= 0 and self._cursor_pos.y() >= 0:
            phys = self._current_phys()
            text += f"    {self._format_color(self._pixel_at_phys(phys))}"
        self._color_osd = text
        self._color_osd_seq += 1
        seq = self._color_osd_seq
        self.update()
        QTimer.singleShot(1200, lambda: self._clear_color_osd(seq))

    def _clear_color_osd(self, seq: int) -> None:
        # 连续切换时，只有最后一次的定时器能清掉浮层
        if seq == self._color_osd_seq and self._color_osd:
            self._color_osd = ""
            self.update()

    def _draw_color_osd(self, p: QPainter) -> None:
        """选区状态下顶部居中的格式提示（放大镜在该状态不显示）。"""
        if not self._color_osd:
            return
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(12)
        p.setFont(f)
        tw = QFontMetrics(f).horizontalAdvance(self._color_osd)
        w, h = tw + 30, 30
        x = (self.width() - w) / 2
        y = 14
        p.setPen(QPen(QColor(ACCENT), 1))
        p.setBrush(QColor(24, 24, 26, 235))
        p.drawRoundedRect(QRectF(x, y, w, h), 6, 6)
        p.setPen(QColor("#f2f2f2"))
        p.drawText(QRectF(x, y, w, h),
                   int(Qt.AlignmentFlag.AlignCenter), self._color_osd)

    def _nudge_cursor(self, dx: int, dy: int) -> None:
        """方向键微操：按物理像素移动真实鼠标指针（1px / Shift 10px）。

        进程是 Per-Monitor V2 DPI 感知，GetCursorPos/SetCursorPos 都是物理坐标。
        不能把步长乘 DPR：150% 缩放下 1*1.5 会被 round 成 2，表现为跳过一个像素。
        """
        if dx == 0 and dy == 0:
            return
        dpr = float(self._dpr)
        phys: QPoint | None = None
        try:
            user32 = ctypes.windll.user32
            pt = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            # 窗口物理原点（GetWindowRect 在 Per-Monitor V2 下返回物理坐标）
            ox = oy = 0
            try:
                wr = wintypes.RECT()
                user32.GetWindowRect(int(self.winId()), ctypes.byref(wr))
                ox, oy = wr.left, wr.top
            except Exception:
                ox = int(round(self._rect.left() * dpr))
                oy = int(round(self._rect.top() * dpr))
            max_x = self._base.width() - 1
            max_y = self._base.height() - 1
            nx = max(0, min(max_x, pt.x - ox + dx))
            ny = max(0, min(max_y, pt.y - oy + dy))
            user32.SetCursorPos(ox + nx, oy + ny)
            phys = QPoint(nx, ny)
        except Exception:
            # Win32 调用失败时退回逻辑坐标步进
            phys = self._cursor_physical(self._cursor_pos + QPoint(dx, dy))

        self._cursor_phys = phys
        # 选区/命中仍用整数逻辑坐标；放大镜与取色使用上面的物理坐标
        logical = QPoint(round(phys.x() / dpr), round(phys.y() / dpr))
        pos = self._clamp(logical)
        self._cursor_pos = pos
        if self._state == "selecting":
            self._cur = pos
        self.update()

    def _draw_magnifier(self, p: QPainter, pos: QPoint) -> None:
        if pos.x() < 0 or pos.y() < 0:
            return
        phys = self._current_phys()
        if phys.x() < 0 or phys.y() < 0:
            return
        dpr = self._dpr
        zoom = 8  # 每个屏幕物理像素放大的倍数
        # 放大图逻辑边长保持约 132；源区域取奇数个整数物理像素，保证中心对齐
        phys_span = int(round(132.0 * dpr / zoom))
        if phys_span % 2 == 0:
            phys_span += 1
        phys_span = max(9, phys_span)
        img = phys_span * zoom / dpr
        anchor = QPointF(phys.x() / dpr, phys.y() / dpr)

        # 面板尺寸：放大图 + 坐标 + 颜色行 + 两行操作提示
        pad = 9
        h_coord, h_color, h_hint = 15, 19, 14
        panel_w = 158
        panel_h = (pad + img + 5 + h_coord + 2 + h_color
                   + 3 + h_hint + 2 + h_hint + pad)

        gap = 22
        x = anchor.x() + gap
        y = anchor.y() + gap
        if x + panel_w > self.width():
            x = anchor.x() - gap - panel_w
        if y + panel_h > self.height():
            y = anchor.y() - gap - panel_h
        x = max(4, min(x, self.width() - panel_w - 4))
        y = max(4, min(y, self.height() - panel_h - 4))

        ix = x + (panel_w - img) / 2
        iy = y + pad
        # 源矩形按物理像素取整，并以光标所在像素为中心，避免小数偏移导致格子错位
        half = (phys_span - 1) // 2
        src = QRectF(phys.x() - half, phys.y() - half,
                     phys_span, phys_span)
        dst = QRectF(ix, iy, img, img)

        p.save()
        # 面板底
        p.setPen(QPen(QColor(255, 255, 255, 28), 1))
        p.setBrush(QColor(24, 24, 26, 238))
        p.drawRoundedRect(QRectF(x, y, panel_w, panel_h), 6, 6)

        # 像素块状放大
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.drawPixmap(dst, self._base_pm, src)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        # 十字准星 + 中心像素框
        cx, cy = ix + img / 2, iy + img / 2
        p.setPen(QPen(QColor(125, 180, 255, 210), 1))
        p.drawLine(QPointF(ix, cy), QPointF(ix + img, cy))
        p.drawLine(QPointF(cx, iy), QPointF(cx, iy + img))
        cell = zoom / self._dpr  # 单个物理像素在逻辑坐标系下的边长
        p.setPen(QPen(QColor("#ffffff"), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(cx - cell / 2, cy - cell / 2, cell, cell))
        p.setPen(QPen(QColor(255, 255, 255, 60), 1))
        p.drawRect(dst)

        col = self._pixel_at_phys(phys)
        mono = QFont("Consolas")
        mono.setPixelSize(11)
        hint_f = QFont("Microsoft YaHei UI")
        hint_f.setPixelSize(10)

        # 坐标
        p.setFont(mono)
        p.setPen(QColor("#9a9aa0"))
        p.drawText(QRectF(x, iy + img + 5, panel_w, h_coord),
                   int(Qt.AlignmentFlag.AlignCenter), f"({phys.x()}, {phys.y()})")

        # 色块 + 颜色值（整组居中）
        value = self._format_color(col)
        p.setFont(mono)
        vm = QFontMetrics(mono)
        vw = vm.horizontalAdvance(value)
        swatch = 13
        group_w = swatch + 6 + vw
        gx = x + (panel_w - group_w) / 2
        gy = iy + img + 5 + h_coord + 2
        p.setPen(QPen(QColor(255, 255, 255, 90), 1))
        p.setBrush(col)
        p.drawRoundedRect(QRectF(gx, gy + (h_color - swatch) / 2, swatch, swatch), 2, 2)
        p.setPen(QColor("#f2f2f2"))
        p.drawText(QRectF(gx + swatch + 6, gy, vw + 2, h_color),
                   int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), value)

        # 操作提示
        p.setFont(hint_f)
        p.setPen(QColor("#8a8a90"))
        hy = gy + h_color + 3
        p.drawText(QRectF(x, hy, panel_w, h_hint),
                   int(Qt.AlignmentFlag.AlignCenter), "按 C 复制颜色值")
        p.drawText(QRectF(x, hy + h_hint + 2, panel_w, h_hint),
                   int(Qt.AlignmentFlag.AlignCenter), "按 Shift 切换 RGB/HEX")

        p.restore()

    # ---------- 选区计算 ----------

    def _current_sel(self) -> QRect:
        if self._state == "selecting":
            return QRect(self._start, self._cur).normalized()
        return self._sel

    def _clamp(self, pt: QPoint) -> QPoint:
        return QPoint(
            max(0, min(self.width(), pt.x())),
            max(0, min(self.height(), pt.y())),
        )

    def _hit_handle(self, pos: QPoint) -> str | None:
        """命中 8 个手柄。整条边框都可拖，角点范围更大一点。"""
        sel = self._sel
        if sel.isEmpty():
            return None
        edge, corner = 6, 11
        x1, y1, x2, y2 = sel.left(), sel.top(), sel.right(), sel.bottom()
        dx, dy = pos.x(), pos.y()
        near_l, near_r = abs(dx - x1) <= corner, abs(dx - x2) <= corner
        near_t, near_b = abs(dy - y1) <= corner, abs(dy - y2) <= corner
        if near_l and near_t:
            return "tl"
        if near_r and near_t:
            return "tr"
        if near_l and near_b:
            return "bl"
        if near_r and near_b:
            return "br"
        if x1 <= dx <= x2:
            if abs(dy - y1) <= edge:
                return "tm"
            if abs(dy - y2) <= edge:
                return "bm"
        if y1 <= dy <= y2:
            if abs(dx - x1) <= edge:
                return "ml"
            if abs(dx - x2) <= edge:
                return "mr"
        return None

    _HANDLE_CURSORS = {
        "tl": Qt.CursorShape.SizeFDiagCursor, "br": Qt.CursorShape.SizeFDiagCursor,
        "tr": Qt.CursorShape.SizeBDiagCursor, "bl": Qt.CursorShape.SizeBDiagCursor,
        "tm": Qt.CursorShape.SizeVerCursor, "bm": Qt.CursorShape.SizeVerCursor,
        "ml": Qt.CursorShape.SizeHorCursor, "mr": Qt.CursorShape.SizeHorCursor,
    }

    # ---------- 鼠标 ----------

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.RightButton:
            # 不在这里立刻关窗：窗口一关，这次的右键抬起就会落到底下的浏览器，
            # 触发它的右键菜单（表现为“穿透蒙版”）。等 release 时再退出。
            self._right_pending = True
            e.accept()
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return
        posf = e.position()
        pos = self._clamp(posf.toPoint())
        self._cursor_pos = pos
        self._cursor_phys = self._cursor_physical(posf)
        if not self._hint_rect.isNull() and self._hint_rect.contains(pos):
            # 点在提示面板上不作数，顺手把它藏掉
            if not self._hint_hidden:
                self._hint_hidden = True
                self.update()
            return
        if os.environ.get("SNIPLITE_DEBUG"):
            import sys as _sys
            print(f"[dbg] press local={pos.toTuple()} global={e.globalPosition().toPoint().toTuple()} "
                  f"win_geo={self.geometry().getRect()} dpr={self._dpr} "
                  f"wh={self.windowHandle().devicePixelRatio()}", file=_sys.stderr, flush=True)

        if self._state == "idle":
            self._begin_selection(pos)
        elif self._state == "selecting":
            self._cur = pos
            self.update()
        elif self._state == "ready":
            handle = self._hit_handle(pos)
            if handle:
                self._resize_mode = handle
                self.setCursor(self._HANDLE_CURSORS[handle])
                self._drag_origin = pos
                self._sel_origin = QRect(self._sel)
                return
            if self._sel.contains(pos):
                if self._tool:
                    self._begin_shape(pos)
                else:
                    self._resize_mode = "move"
                    self._drag_origin = pos
                    self._sel_origin = QRect(self._sel)
            else:
                self._begin_selection(pos)
                self._shapes.clear()
                self._redo.clear()
                self._number_counter = 0
                self.bar.hide()
        self.update()

    def _begin_selection(self, pos: QPoint) -> None:
        self._state = "selecting"
        self._start = pos
        self._cur = pos
        self._sel = QRect()
        self._shapes.clear()
        self._redo.clear()
        self._current = None
        self._number_counter = 0
        self.bar.hide()

    def mouseMoveEvent(self, e) -> None:
        posf = e.position()
        pos = self._clamp(posf.toPoint())
        self._cursor_pos = pos
        self._cursor_phys = self._cursor_physical(posf)

        # 鼠标压到左下角提示上就把它收起来
        over_hint = (not self._hint_rect.isNull()
                     and self._hint_rect.contains(pos))
        if over_hint != self._hint_hidden:
            self._hint_hidden = over_hint
            self.update()

        if self._state == "selecting":
            self._cur = pos
            self.update()
            return

        if self._state == "ready":
            if self._resize_mode == "move":
                self.setCursor(Qt.CursorShape.SizeAllCursor)
                delta = pos - self._drag_origin
                self._sel = self._sel_origin.translated(delta)
                self._constrain_sel_in_window()
                self._position_bar()
                self.update()
                return
            if self._resize_mode:
                cur = self._HANDLE_CURSORS.get(self._resize_mode)
                if cur is not None:
                    self.setCursor(cur)
                self._apply_resize(pos)
                self._position_bar()
                self.update()
                return

            if self._current is not None:
                if isinstance(self._current, PenShape):
                    self._current.add(pos)
                elif isinstance(self._current, (MosaicShape,)):
                    self._current.p2 = pos
                elif isinstance(self._current, (TextShape, NumberShape)):
                    pass
                elif hasattr(self._current, "p2"):
                    self._current.p2 = pos
                self.update()
                return

            # 更新光标形状
            self._update_cursor(pos)

        self.update()

    def _apply_resize(self, pos: QPoint) -> None:
        r = QRect(self._sel_origin)
        mode = self._resize_mode
        left, top, right, bottom = r.left(), r.top(), r.right(), r.bottom()
        if "l" in mode:
            left = pos.x()
        if "r" in mode:
            right = pos.x()
        if "t" in mode:
            top = pos.y()
        if "b" in mode:
            bottom = pos.y()
        new = QRect(QPoint(min(left, right), min(top, bottom)),
                    QPoint(max(left, right), max(top, bottom))).normalized()
        if new.width() < 4:
            new.setWidth(4)
        if new.height() < 4:
            new.setHeight(4)
        self._sel = new.intersected(QRect(0, 0, self.width(), self.height()))

    def _constrain_sel_in_window(self) -> None:
        sel = self._sel
        dx = dy = 0
        if sel.left() < 0:
            dx = -sel.left()
        elif sel.right() > self.width() - 1:
            dx = self.width() - 1 - sel.right()
        if sel.top() < 0:
            dy = -sel.top()
        elif sel.bottom() > self.height() - 1:
            dy = self.height() - 1 - sel.bottom()
        if dx or dy:
            self._sel = sel.translated(dx, dy)

    def contextMenuEvent(self, e) -> None:
        # 右键由我们自己处理，别让 Qt 把它扔给系统/父窗口
        e.accept()

    def mouseReleaseEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.RightButton:
            if self._right_pending:
                self._right_pending = False
                e.accept()
                QTimer.singleShot(0, self._cancel)
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return
        pos = self._clamp(e.position().toPoint())

        if self._state == "selecting":
            rect = QRect(self._start, pos).normalized()
            if os.environ.get("SNIPLITE_DEBUG"):
                import sys as _sys
                print(f"[dbg] release local={pos.toTuple()} start={self._start.toTuple()} "
                      f"rect={rect.getRect()}", file=_sys.stderr, flush=True)
            if rect.width() < 4 or rect.height() < 4:
                self._state = "idle"
                self._sel = QRect()
                self.update()
                return
            self._sel = rect
            self._state = "ready"
            self._position_bar()
            self.bar.show()
            self.bar.raise_()
            self.update()
            return

        if self._state == "ready":
            if self._current is not None:
                self._commit_shape()
            self._resize_mode = None
            self._update_cursor(pos)
            self.update()

    def _commit_shape(self) -> None:
        s = self._current
        self._current = None
        if s is None:
            return
        # 过滤掉没有实际内容的图形
        if isinstance(s, PenShape) and len(s.points) < 2:
            return
        if hasattr(s, "rect") and callable(getattr(s, "rect")):
            r = s.rect()
            if r.width() < 3 and r.height() < 3:
                return
        self._shapes.append(s)
        self._redo.clear()
        self.update()

    def _begin_shape(self, pos: QPoint) -> None:
        color = self.bar.color()
        width = int(self._cfg["stroke_width"])
        tool = self._tool
        if tool == "text":
            self._open_text_editor(pos)
            return
        if tool == "number":
            self._number_counter += 1
            self._shapes.append(
                NumberShape(pos, self._number_counter, color, int(self._cfg["font_size"]) + 8)
            )
            self._redo.clear()
            self.update()
            return
        if tool == "mosaic":
            self._current = MosaicShape(pos, pos, int(self._cfg["mosaic_block"]))
            return
        if tool in ("pen", "highlight"):
            w = width + (6 if tool == "highlight" else 1)
            self._current = TOOL_CLASS[tool](pos, color, w)
            return
        cls = TOOL_CLASS.get(tool)
        if cls:
            self._current = cls(pos, pos, color, width)
        self.update()

    def _update_cursor(self, pos: QPoint) -> None:
        handle = self._hit_handle(pos)
        if handle:
            self.setCursor(self._HANDLE_CURSORS[handle])
            return
        if self._tool:
            self.setCursor(Qt.CursorShape.CrossCursor)
            return
        if self._state == "ready" and self._sel.contains(pos):
            self.setCursor(Qt.CursorShape.SizeAllCursor)
        else:
            self.setCursor(Qt.CursorShape.CrossCursor)

    def mouseDoubleClickEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self._state == "ready":
            pos = self._clamp(e.position().toPoint())
            if self._sel.contains(pos) and not self._tool:
                self._finish("copy")

    # ---------- 文字编辑 ----------

    def _open_text_editor(self, pos: QPoint) -> None:
        self._close_editor()
        self._editor_pos = pos
        ed = QLineEdit(self)
        ed.setPlaceholderText("输入文字，回车确认")
        fs = int(self._cfg["font_size"])
        ed.setStyleSheet(
            "QLineEdit {"
            " background: rgba(26,26,26,215);"
            f" color: {self.bar.color()};"
            " border: 1px solid #e8443a;"
            f" font-family: 'Microsoft YaHei UI'; font-size: {fs}px;"
            " padding: 1px 3px; }"
        )
        ed.setFixedHeight(max(24, fs + 14))
        ed.setFixedWidth(min(300, max(160, self.width() - pos.x() - 8)))
        ed.move(max(0, min(pos.x(), self.width() - ed.width())),
                max(0, min(pos.y() - 2, self.height() - ed.height())))
        ed.show()
        ed.setFocus(Qt.FocusReason.OtherFocusReason)
        ed.returnPressed.connect(self._commit_text)
        ed.installEventFilter(self)
        self._editor = ed

    def _commit_text(self) -> None:
        if not self._editor:
            return
        text = self._editor.text().strip()
        if text:
            self._shapes.append(
                TextShape(self._editor_pos, text, self.bar.color(),
                          int(self._cfg["font_size"]))
            )
            self._redo.clear()
        self._close_editor()
        self.update()

    def _close_editor(self) -> None:
        if self._editor is not None:
            ed = self._editor
            self._editor = None
            ed.hide()
            ed.deleteLater()

    def eventFilter(self, obj, event) -> bool:
        if obj is self._editor and event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Escape:
                self._close_editor()
                self.update()
                return True
        return super().eventFilter(obj, event)

    # ---------- 键盘 ----------

    def focusNextPrevChild(self, next: bool) -> bool:
        # 不让 Tab 被焦点切换吃掉，留给控件模式
        return False

    def keyPressEvent(self, e: QKeyEvent) -> None:
        key = e.key()
        mods = e.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)

        # Tab 切换控件模式（控件模式下由全局钩子接管，这里只是兜底）
        if key == Qt.Key.Key_Tab and not (ctrl or bool(mods & Qt.KeyboardModifier.AltModifier)):
            if self._editor is None:
                self.toggle_control_mode()
            return

        # 文本输入、控件识别、正在拖动画笔时不拦截取色快捷键
        color_keys_free = (
            self._editor is None
            and not self._ctrl_mode
            and self._current is None
        )

        # 取色器：Shift 切换 RGB/HEX（裸 Shift 才响应，不影响方向键步进、Shift+Z）
        if (key == Qt.Key.Key_Shift and not ctrl
                and not bool(mods & Qt.KeyboardModifier.AltModifier)
                and not e.isAutoRepeat() and color_keys_free):
            self._toggle_color_format()
            return

        # 取色器：C 复制鼠标处颜色并退出截图（Ctrl+C 仍是复制选区截图）
        if (key == Qt.Key.Key_C and not ctrl
                and not bool(mods & Qt.KeyboardModifier.AltModifier)
                and color_keys_free):
            if self._copy_picked_color():
                self._cancel()
            return

        if key == Qt.Key.Key_Escape:
            if self._current is not None:
                self._current = None
                self.update()
                return
            if self._tool:
                self._set_tool(None)
                return
            self._cancel()
            return

        # 字母键快速切换标注工具（无修饰键时）
        if not (ctrl or bool(mods & Qt.KeyboardModifier.AltModifier)) \
                and self._state == "ready" and self._editor is None:
            from PySide6.QtCore import Qt as _Qt
            letter = ""
            if 0x41 <= key <= 0x5A:
                letter = chr(key)
            mapped = TOOL_KEYS.get(letter)
            if mapped:
                self._set_tool(None if self._tool == mapped else mapped)
                return
        if ctrl and key == Qt.Key.Key_Z:
            if shift:
                self._redo_last()
            else:
                self._undo_last()
            return
        if ctrl and key == Qt.Key.Key_Y:
            self._redo_last()
            return
        if ctrl and key == Qt.Key.Key_A:
            self._sel = QRect(1, 1, self.width() - 2, self.height() - 2)
            self._state = "ready"
            self._position_bar()
            self.bar.show()
            self.update()
            return
        if ctrl and key == Qt.Key.Key_C:
            self._finish("copy")
            return
        if ctrl and key == Qt.Key.Key_O:
            self._finish("ocr")
            return
        if ctrl and key == Qt.Key.Key_S:
            self._finish("save")
            return
        if ctrl and key == Qt.Key.Key_T:
            self._finish("pin")
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._finish("copy")
            return
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            step = 10 if shift else 1
            dx = -step if key == Qt.Key.Key_Left else step if key == Qt.Key.Key_Right else 0
            dy = -step if key == Qt.Key.Key_Up else step if key == Qt.Key.Key_Down else 0
            if self._state == "ready":
                self._sel = self._sel.translated(dx, dy)
                self._constrain_sel_in_window()
                self._position_bar()
                self.update()
            elif (self._state in ("idle", "selecting")
                  and self._editor is None and not self._ctrl_mode):
                # 未拖出选区 / 正在拖选时，方向键移动真实鼠标，放大镜和选区终点跟随
                self._nudge_cursor(dx, dy)
            return
        super().keyPressEvent(e)

    def _sync_number_counter(self) -> None:
        """让序号计数器等于现有形状里最大的编号，撤销/重做后不会跳号。"""
        self._number_counter = max(
            (s.number for s in self._shapes if isinstance(s, NumberShape)), default=0
        )

    def _undo_last(self) -> None:
        if self._shapes:
            self._redo.append(self._shapes.pop())
            self._sync_number_counter()
            self.update()

    def _redo_last(self) -> None:
        if self._redo:
            self._shapes.append(self._redo.pop())
            self._sync_number_counter()
            self.update()

    # ---------- 工具条 ----------

    def _on_bar(self, name: str) -> None:
        if name == "undo":
            self._undo_last()
        elif name == "redo":
            self._redo_last()
        elif name == "color_changed":
            self.update()
        elif name in ("close", "save", "pin", "copy", "ocr"):
            if name == "close":
                self._cancel()
            else:
                self._finish(name)
        elif name in dict(TOOL_DEFS):
            self._set_tool(None if self._tool == name else name)

    def _set_tool(self, tool: str | None) -> None:
        self._tool = tool
        self.bar.set_tool(tool)
        self._update_cursor(self._cursor_pos)
        self.setFocus(Qt.FocusReason.OtherFocusReason)

    def _position_bar(self) -> None:
        bar = self.bar
        bar.adjustSize()
        w, h = bar.width(), bar.height()
        sel = self._sel
        x = sel.right() - w + 1
        if x + w > self.width() - 4:
            x = self.width() - w - 4
        x = max(4, x)
        y = sel.bottom() + 6
        if y + h > self.height() - 4:
            y = sel.top() - h - 6
        y = max(4, min(y, self.height() - h - 4))
        bar.move(x, y)

    # ---------- 结果 ----------

    def result_image(self) -> QImage:
        sel = self._sel.intersected(QRect(0, 0, self.width(), self.height()))
        if sel.isEmpty():
            return QImage()
        dpr = self._dpr
        src = QRect(
            int(round(sel.x() * dpr)), int(round(sel.y() * dpr)),
            max(1, int(round(sel.width() * dpr))), max(1, int(round(sel.height() * dpr))),
        ).intersected(QRect(0, 0, self._base.width(), self._base.height()))
        img = self._base.copy(src)
        img.setDevicePixelRatio(1.0)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.scale(dpr, dpr)
        p.translate(-sel.x(), -sel.y())
        p.setClipRect(QRectF(sel))
        render_shapes(p, self._shapes, self._base)
        p.end()
        return img

    def _finish(self, action: str) -> None:
        self._close_editor()
        img = self.result_image()
        if img.isNull():
            self._cancel()
            return
        self._last_global = QRect(self._sel.topLeft() + self._rect.topLeft(),
                                  self._sel.size())
        if action == "save":
            self.hide()
            path = self._ask_save_path()
            if path:
                ok = img.save(path)
                if ok:
                    if self._cfg["auto_copy"]:
                        QApplication.clipboard().setImage(img)
                    self.finished.emit(img, "saved")
                    self.close()
                    return
            # 取消保存 → 回到截图状态
            self.show()
            self.raise_()
            self.activateWindow()
            self.setFocus()
            return
        self.finished.emit(img, action)
        self.close()

    def _ask_save_path(self) -> str:
        folder = ensure_save_dir(self._cfg)
        name = datetime.now().strftime("SnipLite_%Y%m%d_%H%M%S.png")
        path, _ = QFileDialog.getSaveFileName(
            None, "保存截图", os.path.join(str(folder), name),
            "PNG 图片 (*.png);;JPEG 图片 (*.jpg);;BMP 图片 (*.bmp)",
        )
        return path

    def _cancel(self) -> None:
        self.finished.emit(None, "cancel")
        self.close()

    def last_global_rect(self) -> QRect:
        """选区在虚拟桌面上的全局矩形（用于原地贴图）。"""
        return QRect(self._last_global)

    def closeEvent(self, e) -> None:
        self._close_editor()
        co, self._ctrl_overlay = self._ctrl_overlay, None
        if co is not None:
            try:
                co.close()
            except Exception:
                pass
        self._ctrl_mode = False
        super().closeEvent(e)