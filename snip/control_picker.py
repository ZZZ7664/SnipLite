"""控件拾取：全屏悬停高亮 UI 控件，支持截图与复制控件文字。

架构要点（已验证）：
- 普通置顶窗口会挡住 UI Automation，必须加 WS_EX_TRANSPARENT（点击穿透），
  UIA 才能识别到下层真实控件；
- 因此窗口收不到鼠标事件，改用 WH_MOUSE_LL / WH_KEYBOARD_LL 全局钩子接管，
  并吞掉左键/右键/滚轮，避免误操作下层应用。
"""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QImage, QPainter, QPen
from PySide6.QtWidgets import QWidget

from . import uia
from .hooks import GlobalHooks, VK_ESCAPE, VK_RETURN
from .overlay import ACCENT, grab_virtual_desktop

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080


def make_click_through(hwnd: int) -> bool:
    try:
        user32 = ctypes.windll.user32
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongW.restype = ctypes.c_long
        user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        user32.SetWindowLongW.restype = ctypes.c_long
        ex = user32.GetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE)
        new = ex | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW
        user32.SetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE, new)
        return True
    except Exception:
        return False


class ControlPicker(QWidget):
    """控件拾取窗口。

    finished(action, payload):
      action = "capture"  payload = (QImage, ControlInfo)
      action = "text"     payload = (str, ControlInfo)
      action = "ocr"      payload = (QImage, ControlInfo)
      action = "cancel"   payload = None
    """

    finished = Signal(str, object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setCursor(Qt.CursorShape.CrossCursor)

        self._vrect = QRect()
        self._dpr = 1.0
        self._base = QImage()
        self._pos = QPointF(0, 0)
        self._chain: list = []
        self._idx = 0
        self._info = uia.ControlInfo()
        self._t_last = 0.0
        self._hooks: GlobalHooks | None = None
        self._busy = False

        self._font_title = QFont("Microsoft YaHei UI", 10)
        self._font_title.setBold(True)
        self._font_body = QFont("Microsoft YaHei UI", 9)
        self._font_small = QFont("Microsoft YaHei UI", 8)

    # ---------- 生命周期 ----------

    def start(self) -> None:
        self._base, self._vrect, self._dpr = grab_virtual_desktop()
        if self._vrect.isNull():
            self._vrect = QRect(0, 0, 1280, 720)
        self.setGeometry(self._vrect)
        self.show()
        self.raise_()
        make_click_through(int(self.winId()))

        self._hooks = GlobalHooks(self)
        self._hooks.mouse_moved.connect(self._on_move)
        self._hooks.left_down.connect(self._on_left)
        self._hooks.right_down.connect(self._on_right)
        self._hooks.wheel.connect(self._on_wheel)
        self._hooks.key_down.connect(self._on_key)
        self._hooks.start()

        # 兜底：防止长时间挂着吞掉鼠标
        self._timeout = QTimer(self)
        self._timeout.setSingleShot(True)
        self._timeout.timeout.connect(self._cancel)
        self._timeout.start(180000)

    def _stop_hooks(self) -> None:
        if self._hooks is not None:
            self._hooks.stop()
            self._hooks = None

    def closeEvent(self, e) -> None:
        try:
            if getattr(self, "_timeout", None) is not None:
                self._timeout.stop()
        except Exception:
            pass
        self._stop_hooks()
        super().closeEvent(e)

    # ---------- 事件 ----------

    def _to_widget(self, phys_x: float, phys_y: float) -> QPointF:
        return QPointF(phys_x / self._dpr - self._vrect.x(),
                       phys_y / self._dpr - self._vrect.y())

    def _on_move(self, x: int, y: int) -> None:
        if self._busy:
            return
        self._pos = self._to_widget(x, y)
        now = time.monotonic()
        if self._chain and (now - self._t_last) * 1000 < 45:
            self.update()
            return
        self._t_last = now
        control = uia.control_at(x, y)
        if control is None:
            self._chain = []
            self._idx = 0
            self._info = uia.ControlInfo()
        else:
            self._chain = uia.chain_of(control, 10)
            self._idx = 0
            self._refresh()
        self.update()

    def _refresh(self) -> None:
        if 0 <= self._idx < len(self._chain):
            self._info = uia.describe(self._chain[self._idx])
        else:
            self._info = uia.ControlInfo()

    def _on_wheel(self, delta: int) -> None:
        if self._busy or not self._chain:
            return
        if delta > 0:
            self._idx = min(len(self._chain) - 1, self._idx + 1)
        else:
            self._idx = max(0, self._idx - 1)
        self._refresh()
        self.update()

    def _on_left(self, x: int, y: int) -> None:
        if self._busy:
            return
        self._grab("capture")

    def _on_right(self, x: int, y: int) -> None:
        self._cancel()

    def _on_key(self, vk: int, ctrl: bool) -> None:
        if self._busy:
            return
        if vk == VK_ESCAPE:
            self._cancel()
        elif vk == VK_RETURN:
            self._grab("capture")
        elif ctrl and vk == ord("C"):
            self._copy_text()
        elif ctrl and vk == ord("S"):
            self._grab("save")

    # ---------- 动作 ----------

    def _cancel(self) -> None:
        self._busy = True
        self.finished.emit("cancel", None)
        self.close()

    def _copy_text(self) -> None:
        info = self._info
        text = (info.text or "").strip()
        if text:
            self._busy = True
            self.finished.emit("text", (text, info))
            self.close()
            return
        # 没有可读文本 → 退回 OCR 识别控件区域
        self._grab("ocr")

    def _grab(self, action: str) -> None:
        """先隐藏自己再抓屏，避免把高亮框画进结果里。"""
        if self._busy:
            return
        info = self._info
        if info.width <= 0 or info.height <= 0:
            return
        self._busy = True
        self.hide()
        QTimer.singleShot(70, lambda: self._grab_now(action))

    def _grab_now(self, action: str) -> None:
        info = self._info
        base, vrect, dpr = grab_virtual_desktop()
        ox = vrect.x() * dpr
        oy = vrect.y() * dpr
        src = QRect(
            int(round(info.rect[0] - ox)), int(round(info.rect[1] - oy)),
            max(1, info.width), max(1, info.height),
        ).intersected(QRect(0, 0, base.width(), base.height()))
        img = base.copy(src) if not src.isEmpty() else QImage()
        if img.isNull():
            self._busy = False
            self.close()
            self.finished.emit("cancel", None)
            return
        self.finished.emit(action, (img, info))
        self.close()

    # ---------- 绘制 ----------

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        size = self.size()
        if size.isEmpty():
            return

        # 1) 遮罩 + 在控件区域挖洞（保持控件原样清晰）
        layer = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(QColor(0, 0, 0, 70))
        target = QRectF()
        if self._info.width > 0 and self._info.height > 0:
            l, t, r, b = self._info.rect
            tl = self._to_widget(l, t)
            target = QRectF(tl.x(), tl.y(),
                            (r - l) / self._dpr, (b - t) / self._dpr)
        if not target.isEmpty():
            lp = QPainter(layer)
            lp.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            lp.fillRect(target, Qt.GlobalColor.transparent)
            lp.end()
        p.drawImage(0, 0, layer)

        if target.isEmpty():
            self._draw_hint(p, "移动到目标控件上")
            p.end()
            return

        # 2) 控件高亮框
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setPen(QPen(QColor(ACCENT), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(target.adjusted(0, 0, -1, -1))
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(QPen(QColor(ACCENT), 1))
        p.drawRect(target.adjusted(-3, -3, 2, 2))

        # 3) 尺寸标记
        w = int(self._info.width / self._dpr)
        h = int(self._info.height / self._dpr)
        label = f"{w} × {h}"
        p.setFont(self._font_small)
        fm = QFontMetrics(self._font_small)
        tw = fm.horizontalAdvance(label) + 10
        tag = QRectF(target.left(), max(0.0, target.top() - 20), tw, 17)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ACCENT))
        p.drawRoundedRect(tag, 3, 3)
        p.setPen(QColor("#ffffff"))
        p.drawText(tag, Qt.AlignmentFlag.AlignCenter, label)

        # 4) 信息面板
        self._draw_panel(p, target)
        p.end()

    def _draw_hint(self, p: QPainter, text: str) -> None:
        p.setFont(self._font_body)
        fm = QFontMetrics(self._font_body)
        w = fm.horizontalAdvance(text) + 28
        h = 30
        rect = QRectF((self.width() - w) / 2, 40, w, h)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(30, 30, 30, 225))
        p.drawRoundedRect(rect, 8, 8)
        p.setPen(QColor("#e6e6e6"))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)

    def _panel_text(self) -> tuple[str, list[str], list[str]]:
        info = self._info
        title = info.summary() or "（无名称控件）"
        rows: list[str] = []
        rows.append(f"类型  {info.control_type or '-'}")
        if info.class_name:
            rows.append(f"类名  {info.class_name}")
        if info.automation_id:
            rows.append(f"ID  {info.automation_id}")
        if info.text:
            rows.append(f"文本来源  {info.text_source or '-'}")
        if not info.enabled:
            rows.append("状态  已禁用")
        preview: list[str] = []
        if info.text:
            flat = info.text.replace("\r\n", "\n")
            for line in flat.split("\n")[:6]:
                line = line.strip()
                if line:
                    preview.append(line[:60])
                if len(preview) >= 4:
                    break
        return title, rows, preview

    def _draw_panel(self, p: QPainter, target: QRectF) -> None:
        title, rows, preview = self._panel_text()
        pad = 12
        width = 360.0

        fm_title = QFontMetrics(self._font_title)
        fm_body = QFontMetrics(self._font_body)
        fm_small = QFontMetrics(self._font_small)

        line_h = fm_body.height() + 2
        head_h = fm_title.height() + 6
        height = pad * 2 + head_h + line_h * len(rows) + 12
        if preview:
            height += line_h * len(preview) + 12
        height += fm_small.height() + 8

        # 位置：鼠标右下方，越界则翻转
        x = self._pos.x() + 18
        y = self._pos.y() + 20
        if x + width > self.width() - 8:
            x = self._pos.x() - width - 18
        if y + height > self.height() - 8:
            y = self._pos.y() - height - 20
        x = max(8.0, min(x, self.width() - width - 8))
        y = max(8.0, min(y, self.height() - height - 8))
        panel = QRectF(x, y, width, height)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(22, 22, 24, 236))
        p.drawRoundedRect(panel, 8, 8)
        p.setPen(QPen(QColor(ACCENT), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(panel, 8, 8)

        cy = y + pad
        # 标题
        p.setFont(self._font_title)
        p.setPen(QColor("#ffffff"))
        text_rect = QRectF(x + pad, cy, width - pad * 2, fm_title.height())
        p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter,
                   fm_title.elidedText(title, Qt.TextElideMode.ElideRight,
                                       int(width - pad * 2)))
        cy += head_h

        # 属性
        p.setFont(self._font_body)
        for row in rows:
            p.setPen(QColor("#a9a9ad"))
            r = QRectF(x + pad, cy, width - pad * 2, line_h)
            p.drawText(r, Qt.AlignmentFlag.AlignVCenter,
                       fm_body.elidedText(row, Qt.TextElideMode.ElideRight,
                                          int(width - pad * 2)))
            cy += line_h

        # 文本预览
        if preview:
            cy += 4
            p.setPen(QPen(QColor(60, 60, 64), 1))
            p.drawLine(QPointF(x + pad, cy), QPointF(x + width - pad, cy))
            cy += 4
            p.setPen(QColor("#dcdcdc"))
            for line in preview:
                r = QRectF(x + pad, cy, width - pad * 2, line_h)
                p.drawText(r, Qt.AlignmentFlag.AlignVCenter,
                           fm_body.elidedText(line, Qt.TextElideMode.ElideRight,
                                              int(width - pad * 2)))
                cy += line_h

        # 底部操作提示
        tips = "左键 截取控件    Ctrl+C 复制文字    Esc 退出"
        if len(self._chain) > 1:
            tips += f"    滚轮 层级 {self._idx + 1}/{len(self._chain)}"
        p.setFont(self._font_small)
        p.setPen(QColor("#8b8b91"))
        p.drawText(QRectF(x + pad, panel.bottom() - pad - fm_small.height(),
                          width - pad * 2, fm_small.height()),
                   Qt.AlignmentFlag.AlignVCenter,
                   fm_small.elidedText(tips, Qt.TextElideMode.ElideRight,
                                       int(width - pad * 2)))