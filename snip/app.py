"""应用主体：托盘、全局热键、截图与贴图流程编排。"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QAction, QGuiApplication, QImage, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QKeySequenceEdit,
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
from . import uia
from .control_picker import ControlPicker
from .ocr_panel import OcrPanel
from .ocr import OcrWorker
from .overlay import CaptureOverlay, grab_virtual_desktop
from .pin import PinWindow
from .winutil import EscapeWatcher, HotkeyThread

HOTKEY_CAPTURE = 1
HOTKEY_PIN = 2
HOTKEY_CONTROL = 3

MENU_STYLE = (
    "QMenu { background:#2b2b2b; color:#e8e8e8; border:1px solid #4d4d4d; padding:4px; }"
    "QMenu::item { padding:6px 26px 6px 16px; border-radius:4px; }"
    "QMenu::item:selected { background:#e8443a; }"
    "QMenu::separator { height:1px; background:#4d4d4d; margin:4px 8px; }"
)

DIALOG_STYLE = """
QDialog { background:#232323; }
QLabel { color:#dcdcdc; font-size:13px; }
QLineEdit, QSpinBox, QKeySequenceEdit {
    background:#2f2f2f; color:#f0f0f0; border:1px solid #4a4a4a;
    border-radius:5px; padding:4px 6px; min-height:22px;
}
QLineEdit:focus, QSpinBox:focus, QKeySequenceEdit:focus { border-color:#e8443a; }
QCheckBox { color:#dcdcdc; font-size:13px; }
QPushButton {
    background:#3a3a3a; color:#e8e8e8; border:1px solid #505050;
    border-radius:6px; padding:5px 16px; min-height:22px;
}
QPushButton:hover { background:#474747; }
QPushButton:default { background:#e8443a; border-color:#e8443a; }
"""


class SettingsDialog(QDialog):
    def __init__(self, cfg: Config, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("SnipLite 设置")
        self.setStyleSheet(DIALOG_STYLE)
        self.setMinimumWidth(430)
        self.cfg = cfg

        form = QFormLayout()
        form.setContentsMargins(18, 18, 18, 10)
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.ed_capture = QKeySequenceEdit(QKeySequence(cfg["hotkey_capture"]))
        self.ed_capture.setClearButtonEnabled(True)
        self.ed_pin = QKeySequenceEdit(QKeySequence(cfg["hotkey_pin"]))
        self.ed_pin.setClearButtonEnabled(True)
        self.ed_control = QKeySequenceEdit(
            QKeySequence(str(cfg.get("hotkey_control", "Alt+X")))
        )
        self.ed_control.setClearButtonEnabled(True)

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
        form.addRow("控件拾取热键", self.ed_control)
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
        hint = QLabel("提示：截图状态下可双击复制、滚轮调整？不需要 —— 直接 Esc 退出。")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#8a8a8a; font-size:12px; padding:0 18px;")
        lay.addWidget(hint)
        lay.addWidget(buttons)
        buttons.setContentsMargins(18, 0, 18, 0)

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "选择保存目录", self.ed_dir.text())
        if d:
            self.ed_dir.setText(d)

    def values(self) -> dict:
        return {
            "hotkey_capture": self.ed_capture.keySequence().toString() or "F1",
            "hotkey_pin": self.ed_pin.keySequence().toString() or "F3",
            "hotkey_control": self.ed_control.keySequence().toString() or "Alt+X",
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
        self._esc: EscapeWatcher | None = None

        # OCR / 控件拾取
        self._ocr = OcrWorker(self)
        self._ocr.finished.connect(self._on_ocr_finished)
        self._ocr.failed.connect(self._on_ocr_failed)
        self._ocr_title = "识别结果"
        self._ocr_panel: OcrPanel | None = None
        self._picker: ControlPicker | None = None

        self._build_tray()
        self._start_hotkeys()
        if self.cfg["show_hotkey_tip"]:
            QTimer.singleShot(600, self._show_startup_tip)

    # ---------- 托盘 ----------

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(app_icon(), self.app)
        self.tray.setToolTip(f"{APP_TITLE}  ({self.cfg['hotkey_capture']} 截图)")

        menu = QMenu()
        menu.setStyleSheet(MENU_STYLE)

        def add(text: str, slot, shortcut: str = "") -> QAction:
            act = QAction(text, menu)
            act.triggered.connect(slot)
            menu.addAction(act)
            return act

        act_cap = add("截图", self.capture)
        act_cap.setShortcut(QKeySequence(self.cfg["hotkey_capture"]))
        act_pin = add("贴图到屏幕", self.pin_from_clipboard)
        act_pin.setShortcut(QKeySequence(self.cfg["hotkey_pin"]))
        menu.addSeparator()
        act_ctl = add("控件拾取（截控件／取文字）", self.start_control_pick)
        act_ctl.setShortcut(QKeySequence(str(self.cfg.get("hotkey_control", "Alt+X"))))
        add("识别剪贴板图片文字", self.ocr_from_clipboard)
        menu.addSeparator()
        add("打开保存目录", self.open_save_dir)
        add("设置…", self.open_settings)
        add("关于", self.show_about)
        menu.addSeparator()
        add("退出", self.quit)
        self._menu = menu

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _show_startup_tip(self) -> None:
        self.tray.showMessage(
            APP_NAME,
            f"已在后台运行。按 {self.cfg['hotkey_capture']} 开始截图，"
            f"{self.cfg['hotkey_pin']} 把剪贴板图片贴到屏幕，"
            f"{self.cfg.get('hotkey_control', 'Alt+X')} 进入控件拾取。",
            QSystemTrayIcon.MessageIcon.Information,
            4000,
        )

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.capture()

    # ---------- 热键 ----------

    def _start_hotkeys(self) -> None:
        if self._hk is not None:
            self._hk.stop()
            self._hk = None
        bindings = [
            (HOTKEY_CAPTURE, str(self.cfg["hotkey_capture"])),
            (HOTKEY_PIN, str(self.cfg["hotkey_pin"])),
            (HOTKEY_CONTROL, str(self.cfg.get("hotkey_control", "Alt+X"))),
        ]
        self._hk = HotkeyThread(bindings)
        self._hk.triggered.connect(self._on_hotkey)
        self._hk.failed.connect(self._on_hotkey_failed)
        self._hk.start()

    def _on_hotkey(self, hid: int) -> None:
        if hid == HOTKEY_CAPTURE:
            self.capture()
        elif hid == HOTKEY_PIN:
            self.pin_from_clipboard()
        elif hid == HOTKEY_CONTROL:
            self.start_control_pick()

    def _on_hotkey_failed(self, ids: list) -> None:
        names = {HOTKEY_CAPTURE: self.cfg["hotkey_capture"],
                 HOTKEY_PIN: self.cfg["hotkey_pin"],
                 HOTKEY_CONTROL: self.cfg.get("hotkey_control", "Alt+X")}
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
                          f"{self.cfg['hotkey_capture']} 截图后点“贴图”。",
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

    # ---------- 控件拾取 ----------

    def start_control_pick(self) -> None:
        if self._picker is not None:
            return
        if not uia.available():
            self.tray.showMessage(
                APP_NAME,
                f"控件识别不可用：{uia.last_error() or '未知原因'}",
                QSystemTrayIcon.MessageIcon.Warning, 5000,
            )
            return
        self._hide_pins_for_capture()
        picker = ControlPicker()
        picker.finished.connect(self._on_picker_finished)
        self._picker = picker
        picker.start()

    def _on_picker_finished(self, action: str, payload) -> None:
        self._restore_pins()
        picker = self._picker
        self._picker = None
        if picker is not None:
            try:
                picker.deleteLater()
            except RuntimeError:
                pass
        if action == "cancel" or payload is None:
            return
        try:
            if action == "capture":
                img, info = payload
                QApplication.clipboard().setImage(img)
                self.tray.showMessage(
                    APP_NAME,
                    f"已复制控件截图 {img.width()}×{img.height()}：{info.summary()}",
                    QSystemTrayIcon.MessageIcon.Information, 2500,
                )
            elif action == "save":
                img, info = payload
                self._save_control_image(img, info)
            elif action == "text":
                text, info = payload
                QApplication.clipboard().setText(text)
                head = text.replace("\n", " ").strip()
                if len(head) > 40:
                    head = head[:40] + "…"
                self.tray.showMessage(
                    APP_NAME,
                    f"已复制控件文字（{len(text)} 字符）：{head}",
                    QSystemTrayIcon.MessageIcon.Information, 3000,
                )
            elif action == "ocr":
                img, info = payload
                self._run_ocr(img, f"控件文字 · {info.summary()}")
        except Exception:
            traceback.print_exc()

    def _save_control_image(self, img: QImage, info) -> None:
        folder = ensure_save_dir(self.cfg)
        name = info.type_cn or "控件"
        from datetime import datetime

        path, _ = QFileDialog.getSaveFileName(
            None, "保存控件截图",
            os.path.join(str(folder), f"控件_{datetime.now():%Y%m%d_%H%M%S}.png"),
            "PNG 图片 (*.png);;JPEG 图片 (*.jpg)",
        )
        if not path:
            return
        if img.save(path):
            QApplication.clipboard().setImage(img)
            self.tray.showMessage(APP_NAME, f"已保存并复制：{path}",
                                  QSystemTrayIcon.MessageIcon.Information, 2500)

    # ---------- 菜单动作 ----------

    def open_save_dir(self) -> None:
        d = ensure_save_dir(self.cfg)
        try:
            os.startfile(str(d))
        except Exception:
            self.tray.showMessage(APP_NAME, f"保存目录：{d}",
                                  QSystemTrayIcon.MessageIcon.Information, 3000)

    def open_settings(self) -> None:
        dlg = SettingsDialog(self.cfg)
        if dlg.exec() == QDialog.DialogCode.Accepted:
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
            self.tray.setToolTip(f"{APP_TITLE}  ({self.cfg['hotkey_capture']} 截图)")
            self.tray.showMessage(APP_NAME, "设置已保存。",
                                  QSystemTrayIcon.MessageIcon.Information, 2000)

    def show_about(self) -> None:
        from PySide6.QtWidgets import QMessageBox

        box = QMessageBox()
        box.setWindowTitle("关于 SnipLite")
        box.setStyleSheet(DIALOG_STYLE)
        box.setWindowIcon(app_icon())
        box.setText(f"<b>SnipLite {VERSION}</b><br>轻量截图 / 贴图 / 文字识别工具")
        box.setInformativeText(
            "截图：{cap}　　贴图：{pin}　　控件拾取：{ctl}<br><br>"
            "选区后：双击或 Ctrl+C 复制，Ctrl+S 保存，Ctrl+T 贴图，"
            "Ctrl+O 识别文字，Esc 退出。<br>"
            "标注：矩形/椭圆/箭头/画笔/荧光笔/文字/马赛克/序号，Ctrl+Z 撤销。<br>"
            "贴图：拖动移动，滚轮缩放，Ctrl+滚轮调透明度，双击或 Esc 关闭。<br>"
            "控件拾取：左键截取控件，Ctrl+C 复制控件文字，滚轮切换层级，Esc 退出。".format(
                cap=self.cfg["hotkey_capture"], pin=self.cfg["hotkey_pin"],
                ctl=self.cfg.get("hotkey_control", "Alt+X"),
            )
        )
        box.exec()

    def quit(self) -> None:
        if self._picker is not None:
            try:
                self._picker.close()
            except Exception:
                pass
            self._picker = None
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