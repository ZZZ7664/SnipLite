"""控件详情面板：右键查看当前控件的完整信息。"""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit,
    QPushButton, QVBoxLayout, QWidget,
)

from . import uia


class ControlInfoPanel(QWidget):
    """无边框置顶面板，展示 UIA 控件信息。"""

    closed = Signal()

    def __init__(self, control, info: uia.ControlInfo,
                 region_img: QImage | None = None,
                 region_getter=None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        # 面板上的右键不要弹菜单、也不要透过它落到下层的浏览器
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setStyleSheet(
            """
            QWidget#panel { background: #232326; border: 1px solid #3d3d42; }
            QLabel { color: #d6d6da; font: 12px 'Microsoft YaHei UI'; }
            QLabel#title { color: #ffffff; font: 600 13px 'Microsoft YaHei UI'; }
            QLabel#key { color: #8b8b91; font: 12px 'Microsoft YaHei UI'; }
            QLabel#val { color: #e8e8ea; font: 12px 'Microsoft YaHei UI'; }
            QPlainTextEdit {
                background: #1a1a1d; color: #dcdce0;
                border: 1px solid #3d3d42; border-radius: 6px;
                font: 12px 'Microsoft YaHei UI'; padding: 4px;
            }
            QPushButton {
                background: #34343a; color: #e8e8ea; border: none;
                border-radius: 6px; padding: 5px 14px; font: 12px 'Microsoft YaHei UI';
            }
            QPushButton:hover { background: #44444c; }
            QPushButton#primary { background: #e8443a; color: #ffffff; }
            QPushButton#primary:hover { background: #f0554b; }
            QPushButton#close {
                background: transparent; color: #9a9aa0; border-radius: 4px;
                font: 14px 'Microsoft YaHei UI'; padding: 0px;
            }
            QPushButton#close:hover { background: #4a3030; color: #ffffff; }
            """
        )
        self._info = info
        self._control = control
        self._drag: QPoint | None = None

        self.resize(460, 460)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        frame = QFrame(self)
        frame.setObjectName("panel")
        lay.addWidget(frame)

        inner = QVBoxLayout(frame)
        inner.setContentsMargins(14, 10, 14, 12)
        inner.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(8)
        title = QLabel(f"控件信息 · {info.summary() or '未知控件'}", frame)
        title.setObjectName("title")
        title.setWordWrap(False)
        head.addWidget(title, 1)
        close_btn = QPushButton("✕", frame)
        close_btn.setObjectName("close")
        close_btn.setFixedSize(22, 22)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.close)
        head.addWidget(close_btn)
        inner.addLayout(head)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(5)
        grid.setColumnStretch(1, 1)

        rows: list[tuple[str, str]] = [
            ("类型", f"{info.control_type}（{info.type_cn}）" if info.type_cn else info.control_type),
            ("名称", info.name or "—"),
            ("类名", info.class_name or "—"),
            ("自动化 ID", info.automation_id or "—"),
            ("进程", "读取中…"),
            ("窗口句柄", f"0x{info.hwnd:X}" if info.hwnd else "—"),
            ("屏幕坐标", f"{info.rect[0]}, {info.rect[1]}"),
            ("尺寸", f"{info.width} × {info.height}（物理像素）"),
            ("文本来源", info.text_source or "—"),
            ("可用模式", "读取中…"),
            ("父链", "读取中…"),
        ]
        self._vals: dict[str, QLabel] = {}
        for i, (k, v) in enumerate(rows):
            key = QLabel(k, frame)
            key.setObjectName("key")
            val = QLabel(v, frame)
            val.setObjectName("val")
            val.setWordWrap(True)
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            grid.addWidget(key, i, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(val, i, 1)
            self._vals[k] = val
        inner.addLayout(grid)

        # 这三个查询都是跨进程 UIA 调用，浏览器上单项可达 30~80ms，
        # 同步做完会让面板迟 1 秒才出现，所以先显示、再一条条补。
        self._jobs = [
            ("进程", lambda: self._proc_text()),
            ("可用模式", lambda: "、".join(uia.patterns(control)) or "—"),
            ("父链", lambda: uia.chain_text(control) or "—"),
        ]
        QTimer.singleShot(0, self._run_next_job)

        text_label = QLabel("可读文本", frame)
        text_label.setObjectName("key")
        inner.addWidget(text_label)

        self._text = QPlainTextEdit(frame)
        self._text.setReadOnly(True)
        preview = (info.text or "").strip()
        self._text.setPlainText(preview if preview else "（该控件没有可读文本）")
        self._text.setMaximumHeight(120)
        inner.addWidget(self._text, 1)
        self._preview = preview

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self._stat = QLabel(f"{len(preview)} 字符", frame)
        self._stat.setObjectName("key")
        foot.addWidget(self._stat)
        foot.addStretch(1)
        self._copy_text = QPushButton("复制文本", frame)
        self._copy_text.setObjectName("primary")
        self._copy_text.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_text.setEnabled(bool(preview))
        self._copy_text.clicked.connect(lambda: self._copy(self._preview))
        foot.addWidget(self._copy_text)
        copy_all = QPushButton("复制全部信息", frame)
        copy_all.setCursor(Qt.CursorShape.PointingHandCursor)
        copy_all.clicked.connect(lambda: self._copy(self._full_text()))
        foot.addWidget(copy_all)
        inner.addLayout(foot)

        # 控件自身没有可读文本时（分组、面板这类容器很常见），用 OCR 认这一块
        self._ocr_btn = QPushButton("识别区域文字", frame)
        self._ocr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._ocr_btn.setVisible(not preview)
        self._ocr_btn.clicked.connect(self._start_ocr)
        foot.insertWidget(2, self._ocr_btn)
        self._worker = None
        self._region_img = region_img
        # 区域图按需裁：面板要第一时间出现，裁图留给点「识别区域文字」时再做
        self._region_getter = region_getter

    def _region(self) -> QImage | None:
        if self._region_img is not None:
            return self._region_img
        if self._region_getter is None:
            return None
        try:
            self._region_img = self._region_getter()
        except Exception:
            self._region_img = None
        return self._region_img

    # ---------- 异步补全 ----------

    def _proc_text(self) -> str:
        """控件本身没有独立窗口句柄时（浏览器、Explorer 里的元素），取所属顶层窗口。"""
        hwnd = self._info.hwnd
        if not hwnd:
            try:
                hwnd = int(self._control.GetTopLevelControl().NativeWindowHandle or 0)
            except Exception:
                hwnd = 0
        return uia.process_name(hwnd) or "—"

    def _run_next_job(self) -> None:
        if not self._jobs:
            return
        key, fn = self._jobs.pop(0)
        try:
            self._vals[key].setText(fn())
        except Exception:
            self._vals[key].setText("—")
        if self._jobs:
            QTimer.singleShot(0, self._run_next_job)

    # ---------- OCR ----------

    def _start_ocr(self) -> None:
        from .ocr import RegionOcr

        img = self._region()
        if img is None or img.isNull():
            self._stat.setText("没有可识别的画面")
            return
        self._ocr_btn.setEnabled(False)
        self._ocr_btn.setText("识别中…")
        self._stat.setText("正在识别…")
        ro = RegionOcr(self)
        ro.finished.connect(self._on_ocr_done)
        self._worker = ro
        ro.start(img)

    def _on_ocr_done(self, text: str) -> None:
        text = (text or "").strip()
        self._ocr_btn.setEnabled(True)
        self._ocr_btn.setText("重新识别")
        if not text:
            self._stat.setText("没识别到文字")
            return
        self._preview = text
        self._text.setPlainText(text)
        self._copy_text.setEnabled(True)
        QApplication.clipboard().setText(text)
        self._stat.setText(f"OCR 识别 {len(text)} 字符，已复制")

    # ---------- 行为 ----------

    def _copy(self, text: str) -> None:
        QApplication.clipboard().setText(text)
        self._stat.setText(f"已复制 {len(text)} 字符")

    def _full_text(self) -> str:
        lines = [f"控件信息：{self._info.summary()}"]
        for k, label in self._vals.items():
            lines.append(f"{k}：{label.text()}")
        text = (self._preview or "").strip()
        if text:
            lines.append("")
            lines.append("可读文本（OCR）" if not self._info.text else "可读文本")
            lines.append(text)
        return "\n".join(lines)

    def show_near(self, global_pos: QPoint, cursor: QPoint) -> None:
        """放在鼠标右下，越界则翻转。"""
        screen = QGuiApplication.screenAt(cursor) or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry() if screen else self.geometry()
        x = global_pos.x() + 18
        y = global_pos.y() + 20
        if x + self.width() > geo.right():
            x = global_pos.x() - self.width() - 18
        if y + self.height() > geo.bottom():
            y = global_pos.y() - self.height() - 20
        x = max(geo.left(), min(x, geo.right() - self.width()))
        y = max(geo.top(), min(y, geo.bottom() - self.height()))
        self.move(x, y)
        self.show()
        self.raise_()

    # ---------- 交互 ----------

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and e.position().y() < 42:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e) -> None:
        if self._drag is not None and e.buttons() & Qt.MouseButton.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e) -> None:
        self._drag = None
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(e)

    def closeEvent(self, e) -> None:
        self.closed.emit()
        super().closeEvent(e)