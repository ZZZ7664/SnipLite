"""贴图浮窗：置顶显示、拖动、滚轮缩放、透明度、右键菜单。"""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QImage, QPainter, QPen, QTransform
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QWidget

from .config import Config, ensure_save_dir

PAD = 8  # 给阴影预留的边距


class PinWindow(QWidget):
    closed = Signal(object)
    request_capture = Signal()
    request_ocr = Signal(object)

    def __init__(self, image: QImage, cfg: Config, top_left: QPoint | None = None) -> None:
        super().__init__(None)
        self._cfg = cfg
        self._img = image
        self._orig_img = QImage(image)
        self._scale = 1.0
        self._hover = False
        self._border = True
        self._drag_from: QPoint | None = None
        self._win_from: QPoint | None = None
        self._resize_mode: str | None = None
        self._resize_origin = QPoint()

        on_top = bool(cfg["pin_on_top"])
        flags = (
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        if on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setMouseTracking(True)
        self.setWindowTitle("SnipLite 贴图")

        self._fit_scale()
        self._apply_size()
        if top_left is not None:
            self.move(top_left)
        else:
            self._place_default()

        self.setWindowOpacity(0.0)
        QTimer.singleShot(0, self._fade_in)

    # ---------- 尺寸与位置 ----------

    def _fit_scale(self) -> None:
        screen = QApplication.screenAt(self._cursor_global()) or QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        max_w = avail.width() * 0.9
        max_h = avail.height() * 0.9
        iw, ih = self._img.width(), self._img.height()
        ratio = min(max_w / iw, max_h / ih, 1.0)
        self._scale = max(0.05, ratio)

    def _cursor_global(self) -> QPoint:
        from PySide6.QtGui import QCursor
        return QCursor.pos()

    def _place_default(self) -> None:
        screen = QApplication.screenAt(self._cursor_global()) or QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else self.rect()
        w, h = self._content_size()
        x = avail.center().x() - w // 2
        y = avail.center().y() - h // 2
        self.move(int(x), int(y))

    def _content_size(self):
        return (max(1, int(round(self._img.width() * self._scale))),
                max(1, int(round(self._img.height() * self._scale))))

    def _apply_size(self) -> None:
        w, h = self._content_size()
        self.resize(w + PAD * 2, h + PAD * 2)

    def _img_rect(self) -> QRectF:
        w, h = self._content_size()
        return QRectF(PAD, PAD, w, h)

    # ---------- 绘制 ----------

    def _fade_in(self) -> None:
        self.setWindowOpacity(1.0)

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        r = self._img_rect()

        if bool(self._cfg["pin_shadow"]):
            for i in range(PAD, 0, -1):
                alpha = int(16 * (1 - i / (PAD + 1)))
                if alpha <= 0:
                    continue
                p.setPen(QPen(QColor(0, 0, 0, alpha), 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(r.adjusted(-i, -i, i, i))

        p.drawImage(r, self._img)

        if self._border and self._hover:
            p.setPen(QPen(QColor(96, 165, 250), 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(r.adjusted(-0.5, -0.5, 0.5, 0.5))
        elif self._border:
            p.setPen(QPen(QColor(0, 0, 0, 40), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(r.adjusted(-0.5, -0.5, 0.5, 0.5))

    # ---------- 交互 ----------

    def enterEvent(self, e) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, e) -> None:
        self._hover = False
        self.update()

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.RightButton:
            self._show_menu(e.globalPosition().toPoint())
            return
        if e.button() == Qt.MouseButton.LeftButton:
            self.activateWindow()
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self._drag_from = e.globalPosition().toPoint()
            self._win_from = self.pos()
            self.raise_()

    def mouseMoveEvent(self, e) -> None:
        if self._drag_from is not None and self._win_from is not None:
            delta = e.globalPosition().toPoint() - self._drag_from
            self.move(self._win_from + delta)

    def mouseReleaseEvent(self, e) -> None:
        self._drag_from = None
        self._win_from = None

    def mouseDoubleClickEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self.close()

    def wheelEvent(self, e) -> None:
        delta = e.angleDelta().y()
        if delta == 0:
            return
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            op = self.windowOpacity()
            op = max(0.2, min(1.0, op + (0.08 if delta > 0 else -0.08)))
            self.setWindowOpacity(op)
            return
        self._zoom(1.1 if delta > 0 else 1 / 1.1, e.position().toPoint())

    def _zoom(self, factor: float, anchor: QPoint) -> None:
        old = self._scale
        new = max(0.05, min(16.0, old * factor))
        if abs(new - old) < 1e-4:
            return
        # 以鼠标位置为锚点缩放
        gpos = self.mapToGlobal(anchor)
        rel = QRectF(self._img_rect())
        rx = (anchor.x() - rel.x()) / max(1.0, rel.width())
        ry = (anchor.y() - rel.y()) / max(1.0, rel.height())
        self._scale = new
        self._apply_size()
        rel2 = self._img_rect()
        new_global = QRectF(self.pos().x(), self.pos().y(), self.width(), self.height())
        target_local_x = rel2.x() + rx * rel2.width()
        target_local_y = rel2.y() + ry * rel2.height()
        self.move(gpos.x() - int(target_local_x), gpos.y() - int(target_local_y))
        self.update()

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.close()
            return
        if e.key() == Qt.Key.Key_Tab:
            self._border = not self._border
            self.update()
            return
        if (e.key() == Qt.Key.Key_R
                and e.modifiers() & Qt.KeyboardModifier.ControlModifier):
            self.request_ocr.emit(self.image())
            return
        super().keyPressEvent(e)

    # ---------- 菜单 ----------

    def _show_menu(self, global_pos: QPoint) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background:#2b2b2b; color:#e8e8e8; border:1px solid #4d4d4d; padding:4px; }"
            "QMenu::item { padding:5px 22px 5px 14px; border-radius:4px; }"
            "QMenu::item:selected { background:#e8443a; }"
        )
        pct = int(round(self._scale * 100))

        a_copy = menu.addAction("复制图像  Ctrl+C")
        a_save = menu.addAction("另存为…  Ctrl+S")
        a_copy_path = menu.addAction("复制到剪贴板并关闭")
        a_ocr = menu.addAction("识别文字  Ctrl+R")
        menu.addSeparator()
        a_zoom100 = menu.addAction("缩放到 100%")
        a_zoomfit = menu.addAction("适应屏幕")
        sub_tf = menu.addMenu("变换")
        a_rot_l = sub_tf.addAction("向左旋转 90°")
        a_rot_r = sub_tf.addAction("向右旋转 90°")
        a_flip_h = sub_tf.addAction("水平翻转")
        a_flip_v = sub_tf.addAction("垂直翻转")
        a_reset = sub_tf.addAction("恢复原始图像")
        menu.addSeparator()
        sub_op = menu.addMenu("透明度")
        for v in (100, 75, 50, 25, 10):
            act = sub_op.addAction(f"{v}%")
            act.setData(v)
        menu.addSeparator()
        a_border = menu.addAction("显示边框")
        a_border.setCheckable(True)
        a_border.setChecked(self._border)
        a_on_top = menu.addAction("窗口置顶")
        a_on_top.setCheckable(True)
        a_on_top.setChecked(bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint))
        menu.addSeparator()
        a_shot = menu.addAction("再截一张  F1")
        a_close = menu.addAction("关闭  Esc")
        a_close_all = menu.addAction("关闭全部贴图")

        chosen = menu.exec(global_pos)
        if chosen is None:
            return
        if chosen is a_copy:
            self.copy_to_clipboard()
        elif chosen is a_save:
            self.save_as()
        elif chosen is a_copy_path:
            self.copy_to_clipboard()
            self.close()
        elif chosen is a_ocr:
            self.request_ocr.emit(self.image())
        elif chosen is a_zoom100:
            self._set_scale(1.0)
        elif chosen is a_zoomfit:
            self._fit_scale()
            self._apply_size()
            self.update()
        elif chosen is a_rot_l:
            self._transform("rot_l")
        elif chosen is a_rot_r:
            self._transform("rot_r")
        elif chosen is a_flip_h:
            self._transform("flip_h")
        elif chosen is a_flip_v:
            self._transform("flip_v")
        elif chosen is a_reset:
            self._img = QImage(self._orig_img)
            self._fit_scale()
            self._apply_size()
            self.update()
        elif chosen is a_border:
            self._border = chosen.isChecked()
            self.update()
        elif chosen is a_on_top:
            self._set_on_top(chosen.isChecked())
        elif chosen is a_shot:
            self.request_capture.emit()
        elif chosen is a_close:
            self.close()
        elif chosen is a_close_all:
            self._close_all()
        elif chosen.parent() is sub_op:
            val = chosen.data()
            if isinstance(val, int):
                self.setWindowOpacity(val / 100.0)

    def _set_scale(self, scale: float) -> None:
        center = self._img_rect().center()
        self._scale = max(0.05, min(16.0, scale))
        self._apply_size()
        self.update()

    def _transform(self, mode: str) -> None:
        pos = self.pos()
        if mode == "rot_l":
            self._img = self._img.transformed(QTransform().rotate(-90))
        elif mode == "rot_r":
            self._img = self._img.transformed(QTransform().rotate(90))
        elif mode == "flip_h":
            self._img = self._img.mirrored(True, False)
        elif mode == "flip_v":
            self._img = self._img.mirrored(False, True)
        self._apply_size()
        self.move(pos)
        self.update()

    def _set_on_top(self, on: bool) -> None:
        pos = self.pos()
        flags = self.windowFlags()
        if on:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.move(pos)
        self.show()

    def _close_all(self) -> None:
        for w in QApplication.topLevelWidgets():
            if isinstance(w, PinWindow):
                w.close()

    # ---------- 输出 ----------

    def copy_to_clipboard(self) -> None:
        QApplication.clipboard().setImage(self._img)

    def save_as(self) -> None:
        folder = ensure_save_dir(self._cfg)
        name = datetime.now().strftime("SnipLite_%Y%m%d_%H%M%S.png")
        path, _ = QFileDialog.getSaveFileName(
            self, "保存贴图", str(folder / name),
            "PNG 图片 (*.png);;JPEG 图片 (*.jpg);;BMP 图片 (*.bmp)",
        )
        if path:
            self._img.save(path)

    def image(self) -> QImage:
        return self._img

    def closeEvent(self, e) -> None:
        self.closed.emit(self)
        super().closeEvent(e)