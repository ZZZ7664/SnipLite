"""控件识别层：截图界面里按 Tab 进入的控件高亮窗口。

为什么单独开一个窗口：
普通截图遮罩是不透明置顶窗口，只要它盖在屏幕上，UIA 的 ElementFromPoint
就只能看到遮罩自己；而给不透明窗口手工加 WS_EX_LAYERED 会让 Qt 的合成失效
（实测暗层直接不显示）。所以控件模式临时把遮罩藏起来，改用这个
「透明背景 + 点击穿透」的窗口画高亮——和系统截图工具的控件拾取同一套路。
"""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from . import uia
from .control_info import ControlInfoPanel
from .hooks import VK_ESCAPE, VK_RETURN, GlobalHooks

ACCENT = "#f5222d"
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020


def make_click_through(hwnd: int) -> bool:
    """让窗口对鼠标透明（本窗口由 Qt 做透明合成，只补 TRANSPARENT 就够了）。"""
    try:
        user32 = ctypes.windll.user32
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongW.restype = ctypes.c_long
        user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        h = wintypes.HWND(hwnd)
        ex = user32.GetWindowLongW(h, GWL_EXSTYLE)
        user32.SetWindowLongW(h, GWL_EXSTYLE, ex | WS_EX_TRANSPARENT)
        return True
    except Exception:
        return False


class ControlOverlay(QWidget):
    """全屏控件高亮层。picked 发出的是本窗口坐标下的控件矩形。"""

    picked = Signal(QRect)      # 选中控件（矩形作为截图选区）
    dismissed = Signal()        # Tab：回到截图选区
    canceled = Signal()         # Esc：退出截图
    select_all = Signal()       # Ctrl+A：回到截图选区并选中整屏

    def __init__(self, base_pm: QPixmap, dark_pm: QPixmap, rect: QRect,
                 dpr: float, parent=None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setGeometry(rect)
        self.setCursor(Qt.CursorShape.ArrowCursor)

        self._base_pm = base_pm
        self._dark_pm = dark_pm
        self._rect = rect
        self._dpr = dpr

        self._chain: list = []
        self._idx = 0
        self._info = uia.ControlInfo()
        self._cursor = QPoint(-1, -1)
        self._hooks: GlobalHooks | None = None
        self._panel: ControlInfoPanel | None = None
        self._panel_ts = 0.0
        self._frozen = False
        self._last_info_pos = (0.0, -999, -999)
        self._hint = ""
        self._hint_ts = 0.0
        self._query_ts = 0.0
        self._done = False

    # ---------- 生命周期 ----------

    def start(self) -> None:
        self.show()
        self.raise_()
        make_click_through(int(self.winId()))

        hooks = GlobalHooks(self)
        hooks.eat_clicks = True
        hooks.eat_keys = True
        hooks.mouse_moved.connect(self._on_move)
        hooks.left_down.connect(self._on_left)
        hooks.right_down.connect(self._on_right)
        hooks.wheel.connect(self._on_wheel)
        hooks.key_down.connect(self._on_key)
        self._hooks = hooks
        hooks.start()

        pt = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        self._on_move(pt.x, pt.y)

    def closeEvent(self, e) -> None:
        self._done = True
        self._stop_hooks()
        self._close_panel()
        super().closeEvent(e)

    def _stop_hooks(self) -> None:
        if self._hooks is not None:
            try:
                self._hooks.stop()
            except Exception:
                pass
            self._hooks = None

    # ---------- 查询 ----------

    def _rect_logical(self) -> QRect:
        info = self._info
        if info.width <= 0 or info.height <= 0:
            return QRect()
        l = int(round(info.rect[0] / self._dpr)) - self._rect.x()
        t = int(round(info.rect[1] / self._dpr)) - self._rect.y()
        w = max(1, int(round(info.width / self._dpr)))
        h = max(1, int(round(info.height / self._dpr)))
        return QRect(l, t, w, h)

    def _refresh(self) -> None:
        if 0 <= self._idx < len(self._chain):
            self._info = uia.describe(self._chain[self._idx])
        else:
            self._info = uia.ControlInfo()

    def _on_move(self, x: int, y: int) -> None:
        if self._done:
            return
        if self._frozen:
            # 详情面板打开后把高亮控件固定住，鼠标怎么动都不再换
            return
        lx = int(round(x / self._dpr)) - self._rect.x()
        ly = int(round(y / self._dpr)) - self._rect.y()
        self._cursor = QPoint(lx, ly)

        now = time.monotonic()
        if self._chain and (now - self._query_ts) * 1000 < 45:
            self.update()
            return
        self._query_ts = now
        self._query_at(x, y)
        self.update()

    def _query_at(self, x: int, y: int) -> None:
        """按物理坐标取控件并刷新当前高亮（父链 + 详情）。"""
        control = uia.control_at(x, y)
        if control is None:
            self._chain = []
            self._idx = 0
            self._info = uia.ControlInfo()
        else:
            self._chain = uia.chain_of(control, 10)
            self._idx = 0
            self._refresh()

    def _on_wheel(self, delta: int) -> None:
        if self._done or not self._chain or self._frozen:
            return
        if delta > 0:
            self._idx = min(len(self._chain) - 1, self._idx + 1)
        else:
            self._idx = max(0, self._idx - 1)
        self._refresh()
        self.update()

    def _in_panel(self, x: int, y: int) -> bool:
        """物理屏幕坐标是否落在详情面板上。"""
        panel = self._panel
        if panel is None:
            return False
        g = panel.frameGeometry()
        dpr = self._dpr or 1.0
        r = QRect(int(round(g.x() * dpr)), int(round(g.y() * dpr)),
                  int(round(g.width() * dpr)), int(round(g.height() * dpr)))
        return r.contains(int(x), int(y))

    def _on_left(self, x: int, y: int) -> None:
        if self._done:
            return
        if self._panel is not None:
            # 点在面板上就交给面板自己处理（按钮、拖标题），别把面板关掉
            if self._in_panel(x, y):
                return
            self._close_panel()
            return
        self._pick()

    def _on_right(self, x: int, y: int) -> None:
        if self._done:
            return
        if self._panel is not None:
            if self._in_panel(x, y):
                return
            # 面板开着又在别处右键：直接钉到新控件上，而不是只把面板关掉
            self._close_panel()
        # 同一次右键有时会到达两次，按「时间+位置」去重，快速换位置右键不受影响
        now = time.monotonic()
        t0, lx, ly = self._last_info_pos
        if now - t0 < 0.15 and abs(x - lx) <= 5 and abs(y - ly) <= 5:
            return
        self._last_info_pos = (now, x, y)
        # 已经查过且这个点就在当前高亮控件里，就不用再查（首次查询浏览器可达 1 秒以上）
        if not self._info_covers(x, y):
            self._query_at(x, y)
        self._show_info(x, y)

    def _info_covers(self, x: int, y: int) -> bool:
        r = self._info.rect
        if not r or r[2] <= r[0] or r[3] <= r[1]:
            return False
        return r[0] <= x <= r[2] and r[1] <= y <= r[3]

    def _on_key(self, vk: int, ctrl: bool) -> None:
        if self._done:
            return
        if vk == VK_ESCAPE:
            if self._panel is not None:
                self._close_panel()
                return
            # Esc = 直接退出整个截图（不再退回上层选区）
            self._finish("canceled")
        elif vk == 0x09:  # Tab
            if self._panel is not None:
                self._close_panel()
                return
            self._finish("dismissed")
        elif vk == VK_RETURN:
            self._pick()
        elif ctrl and vk == ord("C"):
            self._copy_text()
        elif ctrl and vk == ord("A"):
            # 与选区模式一致：Ctrl+A 选中整屏
            if self._panel is not None:
                self._close_panel()
                return
            self._finish("select_all")

    # ---------- 动作 ----------

    def _finish(self, signal_name: str) -> None:
        if self._done:
            return
        self._done = True
        self._stop_hooks()
        self._close_panel()
        self.hide()
        if signal_name == "dismissed":
            self.dismissed.emit()
        elif signal_name == "canceled":
            self.canceled.emit()
        elif signal_name == "select_all":
            self.select_all.emit()
        self.close()

    def _pick(self) -> None:
        r = self._rect_logical()
        if r.isEmpty():
            return
        r = r.intersected(QRect(0, 0, self.width(), self.height()))
        if r.width() < 3 or r.height() < 3:
            return
        if self._done:
            return
        self._done = True
        self._stop_hooks()
        self.hide()
        self.picked.emit(r)
        self.close()

    def _region_image(self) -> QImage | None:
        """把当前控件矩形从原始截图里裁出来（物理像素），供 OCR 用。"""
        info = self._info
        if info.width <= 0 or info.height <= 0 or self._base_pm.isNull():
            return None
        dpr = self._dpr or 1.0
        x = int(round(info.rect[0])) - int(round(self._rect.x() * dpr))
        y = int(round(info.rect[1])) - int(round(self._rect.y() * dpr))
        w = int(round(info.width))
        h = int(round(info.height))
        pw, ph = self._base_pm.width(), self._base_pm.height()
        if x < 0:
            w += x
            x = 0
        if y < 0:
            h += y
            y = 0
        w = min(w, pw - x)
        h = min(h, ph - y)
        if w < 2 or h < 2:
            return None
        return self._base_pm.copy(x, y, w, h).toImage()

    def _copy_text(self) -> None:
        text = (self._info.text or "").strip()
        if not text:
            # 分组/面板这类容器自身没有文本，改认这一块画面
            img = self._region_image()
            if img is None:
                self._pick()
                return
            self._hint = "该控件没有可读文本，正在识别区域…"
            self._hint_ts = time.monotonic()
            self.update()
            from .ocr import RegionOcr

            ro = RegionOcr(self)
            ro.finished.connect(self._on_ctrl_ocr)
            self._ocr_worker = ro
            ro.start(img)
            return
        QApplication.clipboard().setText(text)
        head = text.replace("\n", " ")[:24]
        self._hint = f"已复制控件文字 {len(text)} 字符：{head}"
        self._hint_ts = time.monotonic()
        self.update()
        QTimer.singleShot(2000, self._clear_hint)

    def _on_ctrl_ocr(self, text: str) -> None:
        if self._done:
            return
        text = (text or "").strip()
        if not text:
            self._hint = "这块区域没识别到文字"
        else:
            QApplication.clipboard().setText(text)
            head = text.replace("\n", " ")[:24]
            self._hint = f"已识别并复制 {len(text)} 字符：{head}"
        self._hint_ts = time.monotonic()
        self.update()
        QTimer.singleShot(2600, self._clear_hint)

    def _clear_hint(self) -> None:
        if self._done:
            return
        if time.monotonic() - self._hint_ts > 1.6:
            self._hint = ""
            self.update()

    def _show_info(self, phys_x: int, phys_y: int) -> None:
        if not (0 <= self._idx < len(self._chain)):
            return
        if self._hooks is not None:
            self._hooks.eat_clicks = False
        panel = ControlInfoPanel(self._chain[self._idx], self._info,
                                 region_getter=self._region_image)
        panel.closed.connect(self._on_info_closed)
        self._panel = panel
        self._frozen = True
        gp = QPoint(int(round(phys_x / self._dpr)), int(round(phys_y / self._dpr)))
        panel.show_near(gp, gp)

    def _close_panel(self) -> None:
        panel, self._panel = self._panel, None
        if panel is None:
            return
        try:
            panel.closed.disconnect()
        except Exception:
            pass
        try:
            panel.close()
        except Exception:
            pass
        self._panel_ts = time.monotonic()
        self._frozen = False
        if self._hooks is not None:
            self._hooks.eat_clicks = True

    def _on_info_closed(self) -> None:
        self._panel = None
        self._panel_ts = time.monotonic()
        self._frozen = False
        if self._hooks is not None:
            self._hooks.eat_clicks = True

    # ---------- 绘制 ----------

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        full = QRectF(0, 0, self.width(), self.height())
        p.drawPixmap(full, self._dark_pm, QRectF(self._dark_pm.rect()))

        r = self._rect_logical()
        r = r.intersected(QRect(0, 0, self.width(), self.height())) if not r.isEmpty() else r
        if r.isEmpty():
            self._draw_bar(p, "把鼠标移到要识别的控件上")
            return

        # 控件区域还原成原图，保持清晰
        src = QRectF(r.x() * self._dpr, r.y() * self._dpr,
                     r.width() * self._dpr, r.height() * self._dpr)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.drawPixmap(QRectF(r), self._base_pm, src)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        # 高亮边框
        p.setPen(QPen(QColor(ACCENT), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(r).adjusted(0, 0, -1, -1))

        # 控件名 + 尺寸气泡
        label = self._info.summary() or self._info.control_type or "控件"
        label = f"{label} · {r.width()}×{r.height()}"
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(12)
        p.setFont(f)
        fm = QFontMetrics(f)
        text = fm.elidedText(label, Qt.TextElideMode.ElideRight, 380)
        w = fm.horizontalAdvance(text) + 16
        h = fm.height() + 8
        x = r.left()
        y = r.top() - h - 4
        if y < 2:
            y = r.top() + 4
        if x + w > self.width() - 2:
            x = self.width() - w - 2
        x = max(2, x)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ACCENT))
        p.drawRoundedRect(QRectF(x, y, w, h), 4, 4)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(x, y, w, h), int(Qt.AlignmentFlag.AlignCenter), text)

        if len(self._chain) > 1:
            self._draw_bar(p, f"滚轮切换层级 {self._idx + 1}/{len(self._chain)}")
        else:
            self._draw_bar(p, "")

    def _draw_bar(self, p: QPainter, message: str) -> None:
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(12)
        p.setFont(f)
        fm = QFontMetrics(f)
        tip = ("控件模式　Tab 返回选区 · Esc 退出截图 · 单击选中　Enter 选中 · "
               "Ctrl+C 复制文字 · Ctrl+A 全屏 · 右键详情")
        if self._hint:
            tip = f"{self._hint}　|　{tip}"
        elif message:
            tip = f"{message}　|　{tip}"
        w = fm.horizontalAdvance(tip) + 28
        h = fm.height() + 12
        w = min(w, self.width() - 20)
        x = (self.width() - w) / 2
        y = self.height() - h - 26
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 20, 22, 235))
        p.drawRoundedRect(QRectF(x, y, w, h), 8, 8)
        p.setPen(QPen(QColor(ACCENT), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(x, y, w, h), 8, 8)
        p.setPen(QColor("#e8e8ea"))
        p.drawText(QRectF(x, y, w, h), int(Qt.AlignmentFlag.AlignCenter),
                   fm.elidedText(tip, Qt.TextElideMode.ElideRight, int(w - 16)))