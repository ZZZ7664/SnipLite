"""应用主体：托盘、全局热键、截图与贴图流程编排。"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QColor,
    QGuiApplication,
    QImage,
    QKeySequence,
    QPainter,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSpinBox,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .config import APP_TITLE, APP_NAME, VERSION, Config, ensure_save_dir
from .icons import app_icon
from . import ocr as ocr_mod
from .ocr_panel import OcrPanel
from .ocr import OcrWorker
from .overlay import CaptureOverlay, grab_virtual_desktop
from .pin import PinWindow
from .winutil import (
    EscapeWatcher,
    HotkeyThread,
    MouseButtonHotkeys,
    hotkey_label,
    mouse_hotkey_name,
)

HOTKEY_CAPTURE = 1
HOTKEY_PIN = 2

MENU_STYLE = (
    "QMenu { background:#2b2b2b; color:#e8e8e8; border:1px solid #4d4d4d; padding:4px; }"
    "QMenu::item { padding:6px 26px 6px 16px; border-radius:4px; }"
    "QMenu::item:selected { background:#e8443a; }"
    "QMenu::separator { height:1px; background:#4d4d4d; margin:4px 8px; }"
)

DIALOG_STYLE = """
QDialog { background:#232323; }
QLabel { color:#dcdcdc; font-size:13px; }
QLineEdit, QKeySequenceEdit {
    background:#2f2f2f; color:#f0f0f0; border:1px solid #4a4a4a;
    border-radius:5px; padding:4px 6px; min-height:22px;
}
/* 数字框右侧留出按钮宽度，否则输入区会盖住一半按钮，点不中 */
QSpinBox {
    background:#2f2f2f; color:#f0f0f0; border:1px solid #4a4a4a;
    border-radius:5px; padding:4px 28px 4px 6px; min-height:22px;
}
QSpinBox::up-button, QSpinBox::down-button {
    subcontrol-origin: border; width:22px; background:#45454e;
    border-left:1px solid #4a4a4a;
}
QSpinBox::up-button {
    subcontrol-position: top right; margin:1px 1px 0 0; border-top-right-radius:4px;
    border-bottom:1px solid #4a4a4a;
}
QSpinBox::down-button {
    subcontrol-position: bottom right; margin:0 1px 1px 0;
    border-bottom-right-radius:4px; border-top:1px solid #4a4a4a;
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover { background:#64646f; }
QSpinBox::up-button:pressed, QSpinBox::down-button:pressed { background:#e8443a; }
QLineEdit:focus, QSpinBox:focus, QKeySequenceEdit:focus { border-color:#e8443a; }
QCheckBox { color:#dcdcdc; font-size:13px; }
QPushButton {
    background:#3a3a3a; color:#e8e8e8; border:1px solid #505050;
    border-radius:6px; padding:5px 16px; min-height:22px;
}
QPushButton:hover { background:#474747; }
QPushButton:default { background:#e8443a; border-color:#e8443a; }
"""


def _draw_triangle(path: str, up: bool) -> None:
    """画一个白色小三角存成 PNG（QSS 的 spinbox 箭头只能引用图片）。"""
    img = QImage(24, 24, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#e6e6ea"))
    if up:
        pts = [QPointF(5.0, 14.5), QPointF(19.0, 14.5), QPointF(12.0, 6.5)]
    else:
        pts = [QPointF(5.0, 9.5), QPointF(19.0, 9.5), QPointF(12.0, 17.5)]
    p.drawPolygon(QPolygonF(pts))
    p.end()
    img.save(path)


def _spin_arrows() -> tuple[str, str]:
    """生成数字框的上下箭头图标，返回可写进 QSS 的路径；失败返回空串。"""
    base = Path(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")) / "SnipLite" / "ui"
    try:
        base.mkdir(parents=True, exist_ok=True)
        up = base / "arrow_up.png"
        down = base / "arrow_down.png"
        if not up.exists() or not down.exists():
            _draw_triangle(str(up), True)
            _draw_triangle(str(down), False)
        return up.as_posix(), down.as_posix()
    except Exception:
        return "", ""


def dialog_style() -> str:
    """设置对话框样式。箭头图标是运行时生成的，所以要拼进 QSS。"""
    up, down = _spin_arrows()
    if not up or not down:
        return DIALOG_STYLE
    return DIALOG_STYLE + (
        f'QSpinBox::up-arrow {{ image:url("{up}"); width:11px; height:11px; }}'
        f'QSpinBox::down-arrow {{ image:url("{down}"); width:11px; height:11px; }}'
    )


def _normalize_seq(seq: str) -> str:
    """把 Qt 的按键名换成 parse_hotkey 认识的写法。"""
    alias = {
        "pgup": "PageUp", "pgdown": "PageDown", "del": "Delete", "ins": "Insert",
        "return": "Enter", "prtsc": "PrintScreen", "space": "Space",
        "backspace": "Backspace", "esc": "Esc",
    }
    out = []
    for part in seq.split("+"):
        out.append(alias.get(part.lower(), part))
    return "+".join(out)


class HotkeyEdit(QLineEdit):
    """热键录制框：键盘组合和鼠标侧键都能录进来。

    QKeySequenceEdit 存不下鼠标侧键，所以这里自己维护一个字符串值。
    """

    def __init__(self, value: str = "") -> None:
        super().__init__()
        self.setReadOnly(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._value = str(value or "")
        self._capturing = False
        self._show_value()

    def value(self) -> str:
        return self._value

    def _show_value(self) -> None:
        self.setText(hotkey_label(self._value))

    def _begin(self) -> None:
        self._capturing = True
        self.setText("按下快捷键…")

    def _finish(self, value: str | None) -> None:
        if value:
            self._value = value
        self._capturing = False
        self._show_value()

    def focusInEvent(self, e) -> None:
        super().focusInEvent(e)
        self._begin()

    def focusOutEvent(self, e) -> None:
        if self._capturing:
            self._capturing = False
            self._show_value()
        super().focusOutEvent(e)

    def event(self, ev) -> bool:
        # Tab 会被焦点切换吃掉，先在这里截下来
        if (ev.type() == QEvent.Type.KeyPress and self._capturing
                and ev.key() == Qt.Key.Key_Tab):
            self._finish("Tab")
            return True
        return super().event(ev)

    def keyPressEvent(self, e) -> None:
        if not self._capturing:
            self._begin()
            return
        key = e.key()
        if key in (Qt.Key.Key_Control, Qt.Key.Key_Shift,
                   Qt.Key.Key_Alt, Qt.Key.Key_Meta):
            return  # 只按了修饰键，继续等主键
        if key == Qt.Key.Key_Escape:
            self._finish(None)
            return
        seq = QKeySequence(e.keyCombination()).toString(
            QKeySequence.SequenceFormat.PortableText
        )
        if not seq:
            return
        self._finish(_normalize_seq(seq))

    def mousePressEvent(self, e) -> None:
        super().mousePressEvent(e)
        if not self._capturing:
            self._begin()
            return
        btn = e.button()
        if btn == Qt.MouseButton.BackButton:
            self._finish("XButton1")
        elif btn == Qt.MouseButton.ForwardButton:
            self._finish("XButton2")


class SettingsDialog(QDialog):
    def __init__(self, cfg: Config, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("SnipLite 设置")
        self.setStyleSheet(dialog_style())
        self.setMinimumWidth(430)
        self.cfg = cfg

        form = QFormLayout()
        form.setContentsMargins(18, 18, 18, 10)
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.ed_capture = HotkeyEdit(str(cfg["hotkey_capture"]))
        self.ed_pin = HotkeyEdit(str(cfg["hotkey_pin"]))

        self.ed_dir = QLineEdit(str(cfg["save_dir"]))
        btn_browse = QPushButton("浏览")
        btn_browse.clicked.connect(self._browse)
        row_dir = QHBoxLayout()
        row_dir.setSpacing(6)
        row_dir.addWidget(self.ed_dir, 1)
        row_dir.addWidget(btn_browse)
        w_dir = QWidget()
        w_dir.setLayout(row_dir)

        self.sp_block = QSpinBox()
        self.sp_block.setRange(4, 48)
        self.sp_block.setValue(int(cfg["mosaic_block"]))
        self.sp_block.setSuffix(" px")

        self.sp_width = QSpinBox()
        self.sp_width.setRange(1, 10)
        self.sp_width.setValue(int(cfg["stroke_width"]))
        self.sp_width.setSuffix(" px")

        self.sp_font = QSpinBox()
        self.sp_font.setRange(10, 72)
        self.sp_font.setValue(int(cfg["font_size"]))
        self.sp_font.setSuffix(" px")

        self.sp_alpha = QSpinBox()
        self.sp_alpha.setRange(0, 220)
        self.sp_alpha.setValue(int(cfg["mask_alpha"]))

        self.cb_copy = QCheckBox("完成后自动复制到剪贴板")
        self.cb_copy.setChecked(bool(cfg["auto_copy"]))
        self.cb_top = QCheckBox("贴图窗口默认置顶")
        self.cb_top.setChecked(bool(cfg["pin_on_top"]))
        self.cb_shadow = QCheckBox("贴图窗口显示阴影")
        self.cb_shadow.setChecked(bool(cfg["pin_shadow"]))
        self.cb_hide = QCheckBox("截图时隐藏已有贴图")
        self.cb_hide.setChecked(bool(cfg.get("pin_hide_on_capture", True)))
        self.cb_esc = QCheckBox("鼠标悬停在贴图上时，Esc 直接关闭（全局监听）")
        self.cb_esc.setChecked(bool(cfg.get("escape_global", True)))

        form.addRow("截图热键", self.ed_capture)
        form.addRow("贴图热键", self.ed_pin)
        form.addRow("保存目录", w_dir)
        form.addRow("马赛克颗粒", self.sp_block)
        form.addRow("描边宽度", self.sp_width)
        form.addRow("文字字号", self.sp_font)
        form.addRow("遮罩浓度", self.sp_alpha)
        form.addRow("", self.cb_copy)
        form.addRow("", self.cb_top)
        form.addRow("", self.cb_shadow)
        form.addRow("", self.cb_hide)
        form.addRow("", self.cb_esc)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 12)
        lay.addLayout(form)
        hint = QLabel("热键可以录键盘组合，也可以在框里直接按鼠标侧键（后退键=侧键1，前进键=侧键2）。")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#8a8a8a; font-size:12px; padding:0 18px;")
        lay.addWidget(hint)
        lay.addWidget(buttons)
        buttons.setContentsMargins(18, 0, 18, 0)
        # 打开设置时别把焦点丢在热键框里，否则一按键就被录走
        QTimer.singleShot(0, lambda: buttons.button(
            QDialogButtonBox.StandardButton.Ok).setFocus())

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "选择保存目录", self.ed_dir.text())
        if d:
            self.ed_dir.setText(d)

    def values(self) -> dict:
        return {
            "hotkey_capture": self.ed_capture.value() or "F1",
            "hotkey_pin": self.ed_pin.value() or "F3",
            "save_dir": self.ed_dir.text().strip(),
            "mosaic_block": self.sp_block.value(),
            "stroke_width": self.sp_width.value(),
            "font_size": self.sp_font.value(),
            "mask_alpha": self.sp_alpha.value(),
            "auto_copy": self.cb_copy.isChecked(),
            "pin_on_top": self.cb_top.isChecked(),
            "pin_shadow": self.cb_shadow.isChecked(),
            "pin_hide_on_capture": self.cb_hide.isChecked(),
            "escape_global": self.cb_esc.isChecked(),
        }


class SnipLiteApp(QObject):
    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self.app = app
        self.cfg = Config()
        self.pins: list[PinWindow] = []
        self._overlay: CaptureOverlay | None = None
        self._capturing = False
        self._hidden_pins: list[PinWindow] = []
        self._hk: HotkeyThread | None = None
        self._mhk: MouseButtonHotkeys | None = None
        self._esc: EscapeWatcher | None = None

        # OCR
        self._ocr = OcrWorker(self)
        self._ocr.finished.connect(self._on_ocr_finished)
        self._ocr.failed.connect(self._on_ocr_failed)
        self._ocr_title = "识别结果"
        self._ocr_panel: OcrPanel | None = None

        self._build_tray()
        self._start_hotkeys()
        if self.cfg["show_hotkey_tip"]:
            QTimer.singleShot(600, self._show_startup_tip)
        # 控件详情面板第一次 show 要 1 秒多（QSS + 字体 + 原生窗口的首次初始化），
        # 放到启动后空闲时预热一次，右键才不会等
        QTimer.singleShot(3000, self._warmup_control_panel)

    def _warmup_control_panel(self) -> None:
        """静默预热：UIA 首次查询 + 详情面板首次显示。"""
        try:
            from . import uia as _uia

            _uia.available()
            _uia.control_at(0, 0)
        except Exception:
            pass
        try:
            from .control_info import ControlInfoPanel
            from . import uia as _uia

            info = _uia.ControlInfo(control_type="WarmupControl")
            panel = ControlInfoPanel(None, info)
            panel.setWindowOpacity(0.0)
            panel.move(-20000, -20000)
            panel.show()
            QTimer.singleShot(400, panel.close)
            QTimer.singleShot(800, panel.deleteLater)
        except Exception:
            pass

    # ---------- 托盘 ----------

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(app_icon(), self.app)

        menu = QMenu()
        menu.setStyleSheet(MENU_STYLE)

        def add(text: str, slot) -> QAction:
            act = QAction(text, menu)
            act.triggered.connect(slot)
            menu.addAction(act)
            return act

        self._act_capture = add("截图", self.capture)
        self._act_pin = add("贴图到屏幕", self.pin_from_clipboard)
        menu.addSeparator()
        add("识别剪贴板图片文字", self.ocr_from_clipboard)
        menu.addSeparator()
        add("打开保存目录", self.open_save_dir)
        add("设置…", self.open_settings)
        add("关于", self.show_about)
        menu.addSeparator()
        add("退出", self.quit)
        self._menu = menu

        self._apply_tray_hotkeys()
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _apply_tray_hotkeys(self) -> None:
        """按当前配置刷新托盘 tooltip 与右键菜单里的快捷键显示。"""
        cap = str(self.cfg["hotkey_capture"])
        pin = str(self.cfg["hotkey_pin"])
        self.tray.setToolTip(f"{APP_TITLE}  ({hotkey_label(cap)} 截图)")
        for act, combo, base in (
            (self._act_capture, cap, "截图"),
            (self._act_pin, pin, "贴图到屏幕"),
        ):
            if mouse_hotkey_name(combo):
                # 鼠标侧键无法用 QKeySequence 表示，直接写进菜单文字
                act.setShortcut(QKeySequence())
                act.setText(f"{base}（{hotkey_label(combo)}）")
            else:
                act.setText(base)
                act.setShortcut(QKeySequence(combo))

    def _show_startup_tip(self) -> None:
        self.tray.showMessage(
            APP_NAME,
            f"已在后台运行。按 {hotkey_label(self.cfg['hotkey_capture'])} 开始截图"
            f"（按 Tab 可切换控件识别），{hotkey_label(self.cfg['hotkey_pin'])} 把剪贴板图片贴到屏幕。",
            QSystemTrayIcon.MessageIcon.Information,
            4000,
        )

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        # 单击托盘图标直接截图；双击时第一次单击已触发，忽略 DoubleClick 避免重复截图
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.capture()

    # ---------- 热键 ----------

    def _start_hotkeys(self) -> None:
        self._stop_hotkeys()
        bindings = []
        mouse_bindings: dict[str, int] = {}
        for hid, combo in ((HOTKEY_CAPTURE, str(self.cfg["hotkey_capture"])),
                           (HOTKEY_PIN, str(self.cfg["hotkey_pin"]))):
            name = mouse_hotkey_name(combo)
            if name:
                mouse_bindings[name] = hid
            else:
                bindings.append((hid, combo))
        if bindings:
            self._hk = HotkeyThread(bindings)
            self._hk.triggered.connect(self._on_hotkey)
            self._hk.failed.connect(self._on_hotkey_failed)
            self._hk.start()
        if mouse_bindings:
            self._mhk = MouseButtonHotkeys(set(mouse_bindings))
            self._mhk.triggered.connect(
                lambda name: self._on_hotkey(mouse_bindings.get(name, 0))
            )
            self._mhk.start()

    def _stop_hotkeys(self) -> None:
        if self._hk is not None:
            self._hk.stop()
            self._hk = None
        if self._mhk is not None:
            self._mhk.stop()
            self._mhk = None

    def _on_hotkey(self, hid: int) -> None:
        if hid == HOTKEY_CAPTURE:
            self.capture()
        elif hid == HOTKEY_PIN:
            self.pin_from_clipboard()

    def _on_hotkey_failed(self, ids: list) -> None:
        names = {HOTKEY_CAPTURE: hotkey_label(self.cfg["hotkey_capture"]),
                 HOTKEY_PIN: hotkey_label(self.cfg["hotkey_pin"])}
        lost = "、".join(str(names.get(i, i)) for i in ids)
        self.tray.showMessage(
            APP_NAME,
            f"热键 {lost} 被其他程序占用，注册失败。可在设置里换一个组合键。",
            QSystemTrayIcon.MessageIcon.Warning,
            5000,
        )

    # ---------- 截图 ----------

    def capture(self) -> None:
        if self._capturing or self._overlay is not None:
            return
        self._capturing = True
        self._hide_pins_for_capture()
        delay = max(0, int(self.cfg["capture_delay_ms"]))
        QTimer.singleShot(delay, self._do_capture)

    def _do_capture(self) -> None:
        self._capturing = False
        try:
            base, rect, dpr = grab_virtual_desktop()
        except Exception:
            traceback.print_exc()
            self._restore_pins()
            return
        if base.isNull() or rect.isEmpty():
            self._restore_pins()
            return
        ov = CaptureOverlay(base, rect, self.cfg, dpr)
        ov.finished.connect(self._on_overlay_finished)
        self._overlay = ov
        ov.start()

    def _hide_pins_for_capture(self) -> None:
        self._hidden_pins = []
        if not bool(self.cfg.get("pin_hide_on_capture", True)):
            return
        for p in list(self.pins):
            if p.isVisible():
                self._hidden_pins.append(p)
                p.hide()

    def _restore_pins(self) -> None:
        for p in self._hidden_pins:
            try:
                p.show()
            except RuntimeError:
                pass
        self._hidden_pins = []

    def _on_overlay_finished(self, img, action: str) -> None:
        pin_rect = None
        if self._overlay is not None:
            pin_rect = self._overlay.last_global_rect()
        self._restore_pins()
        self._overlay = None
        if img is None:
            return
        try:
            if action in ("copy", "pin"):
                QApplication.clipboard().setImage(img)
            if action == "pin":
                pos = pin_rect.topLeft() if pin_rect is not None else None
                self._create_pin(img, pos)
            elif action == "ocr":
                self._run_ocr(img, "截图文字")
        except Exception:
            traceback.print_exc()

    # ---------- 贴图 ----------

    def _create_pin(self, img: QImage, pos: QPoint | None = None) -> PinWindow | None:
        if img.isNull():
            return None
        pin = PinWindow(img, self.cfg, pos)
        pin.closed.connect(self._on_pin_closed)
        pin.request_capture.connect(self.capture)
        pin.request_ocr.connect(lambda im: self._run_ocr(im, "贴图文字"))
        pin.show()
        pin.raise_()
        self.pins.append(pin)
        self._ensure_escape_watcher(True)
        return pin

    def _on_pin_closed(self, pin) -> None:
        try:
            self.pins.remove(pin)
        except ValueError:
            pass
        if not self.pins:
            self._ensure_escape_watcher(False)

    # ---------- 贴图上的 Esc ----------

    def _pin_hwnds(self) -> set[int]:
        out = set()
        for p in list(self.pins):
            try:
                if p.isVisible():
                    out.add(int(p.winId()))
            except RuntimeError:
                pass
        return out

    def _ensure_escape_watcher(self, on: bool) -> None:
        if on:
            if self._esc is not None:
                return
            if not bool(self.cfg.get("escape_global", True)):
                return
            self._esc = EscapeWatcher(self._pin_hwnds)
            self._esc.escaped.connect(self._close_pin_under_cursor)
            self._esc.start()
        else:
            if self._esc is not None:
                self._esc.stop()
                self._esc = None

    def _close_pin_under_cursor(self) -> None:
        from PySide6.QtGui import QCursor

        pos = QCursor.pos()
        for pin in reversed(list(self.pins)):
            try:
                if pin.frameGeometry().contains(pos):
                    pin.close()
                    return
            except RuntimeError:
                continue
        if self.pins:
            self.pins[-1].close()

    def pin_from_clipboard(self) -> None:
        from PySide6.QtGui import QCursor

        cb = QApplication.clipboard()
        img = cb.image()
        if img.isNull():
            md = cb.mimeData()
            if md is not None and md.hasUrls():
                for url in md.urls():
                    local = url.toLocalFile()
                    if local and Path(local).exists():
                        loaded = QImage(local)
                        if not loaded.isNull():
                            img = loaded
                            break
        if img.isNull():
            self.tray.showMessage(
                APP_NAME, "剪贴板里没有图片。先复制一张图，或按 "
                          f"{hotkey_label(self.cfg['hotkey_capture'])} 截图后点“贴图”。",
                QSystemTrayIcon.MessageIcon.Information, 3000,
            )
            return
        pos = QCursor.pos() + QPoint(16, 16)
        self._create_pin(img, pos)

    # ---------- OCR ----------

    def ocr_from_clipboard(self) -> None:
        cb = QApplication.clipboard()
        img = cb.image()
        if img.isNull():
            md = cb.mimeData()
            if md is not None and md.hasUrls():
                for url in md.urls():
                    local = url.toLocalFile()
                    if local and Path(local).exists():
                        loaded = QImage(local)
                        if not loaded.isNull():
                            img = loaded
                            break
        if img.isNull():
            self.tray.showMessage(
                APP_NAME, "剪贴板里没有图片。",
                QSystemTrayIcon.MessageIcon.Information, 2500,
            )
            return
        self._run_ocr(img, "剪贴板文字")

    def _run_ocr(self, img, title: str = "识别结果") -> None:
        if img is None or img.isNull():
            return
        if not ocr_mod.available():
            self.tray.showMessage(
                APP_NAME,
                f"系统 OCR 不可用：{ocr_mod.last_error() or '未知原因'}",
                QSystemTrayIcon.MessageIcon.Warning, 5000,
            )
            return
        if self._ocr.busy:
            self.tray.showMessage(APP_NAME, "上一次识别还没完成，请稍候。",
                                  QSystemTrayIcon.MessageIcon.Information, 2000)
            return
        self._ocr_title = title
        self._ocr.recognize(img)

    def _on_ocr_finished(self, result) -> None:
        text = (result.text or "").strip()
        if not text:
            self.tray.showMessage(APP_NAME, "没识别到文字，试试框选得更紧一些。",
                                  QSystemTrayIcon.MessageIcon.Information, 3000)
            return
        if bool(self.cfg.get("ocr_auto_copy", True)):
            QApplication.clipboard().setText(text)
        if bool(self.cfg.get("ocr_show_panel", True)):
            self._show_ocr_panel(text)
        else:
            self.tray.showMessage(
                APP_NAME, f"已识别 {len(text)} 个字符并复制到剪贴板。",
                QSystemTrayIcon.MessageIcon.Information, 2500,
            )

    def _on_ocr_failed(self, msg: str) -> None:
        self.tray.showMessage(APP_NAME, f"OCR 失败：{msg}",
                              QSystemTrayIcon.MessageIcon.Warning, 5000)

    def _show_ocr_panel(self, text: str, title: str | None = None) -> None:
        if self._ocr_panel is not None:
            try:
                self._ocr_panel.close()
            except RuntimeError:
                pass
            self._ocr_panel = None
        panel = OcrPanel(text, title or self._ocr_title)
        panel.closed.connect(self._on_ocr_panel_closed)
        self._ocr_panel = panel
        panel.show_centered()

    def _on_ocr_panel_closed(self) -> None:
        self._ocr_panel = None

    # ---------- 菜单动作 ----------

    def open_save_dir(self) -> None:
        d = ensure_save_dir(self.cfg)
        try:
            os.startfile(str(d))
        except Exception:
            self.tray.showMessage(APP_NAME, f"保存目录：{d}",
                                  QSystemTrayIcon.MessageIcon.Information, 3000)

    def open_settings(self) -> None:
        # 改热键前先注销全局热键：否则在输入框里按旧组合键会直接触发截图/贴图
        self._stop_hotkeys()
        accepted = False
        try:
            dlg = SettingsDialog(self.cfg)
            accepted = dlg.exec() == QDialog.DialogCode.Accepted
        finally:
            # 不论确定还是取消，都要把热键恢复回来
            self._start_hotkeys()
        if not accepted:
            return
        for k, v in dlg.values().items():
            self.cfg[k] = v
        self.cfg.save()
        ensure_save_dir(self.cfg)
        self._start_hotkeys()
        if self._esc is not None and not bool(self.cfg.get("escape_global", True)):
            self._esc.stop()
            self._esc = None
        elif self.pins and self._esc is None:
            self._ensure_escape_watcher(True)
        self._apply_tray_hotkeys()
        self.tray.showMessage(APP_NAME, "设置已保存。",
                              QSystemTrayIcon.MessageIcon.Information, 2000)

    def show_about(self) -> None:
        from PySide6.QtWidgets import QMessageBox

        box = QMessageBox()
        box.setWindowTitle("关于 SnipLite")
        box.setStyleSheet(dialog_style())
        box.setWindowIcon(app_icon())
        box.setText(f"<b>SnipLite {VERSION}</b><br>轻量截图 / 贴图 / 文字识别工具")
        box.setInformativeText(
            "截图：{cap}　　贴图：{pin}<br><br>"
            "选区后：双击或 Ctrl+C 复制，Ctrl+S 保存，Ctrl+T 贴图，"
            "Ctrl+O 识别文字，Esc 退出。<br>"
            "标注：矩形/椭圆/箭头/画笔/荧光笔/文字/马赛克/序号，Ctrl+Z 撤销。<br>"
            "控件识别：截图界面按 Tab 切换，单击选中控件，Ctrl+C 复制控件文字，"
            "右键查看详情，滚轮切换层级。<br>"
            "贴图：拖动移动，滚轮缩放，Ctrl+滚轮调透明度，双击或 Esc 关闭。".format(
                cap=self.cfg["hotkey_capture"], pin=self.cfg["hotkey_pin"],
            )
        )
        box.exec()

    def quit(self) -> None:
        if self._ocr_panel is not None:
            try:
                self._ocr_panel.close()
            except Exception:
                pass
            self._ocr_panel = None
        if self._hk is not None:
            self._hk.stop()
        if self._esc is not None:
            self._esc.stop()
            self._esc = None
        for p in list(self.pins):
            try:
                p.close()
            except Exception:
                pass
        self.tray.hide()
        self.app.quit()


