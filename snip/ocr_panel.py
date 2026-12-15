"""OCR 结果面板：可编辑文本 + 一键复制。"""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeyEvent
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
    QVBoxLayout, QWidget,
)


class OcrPanel(QWidget):
    closed = Signal()

    def __init__(self, text: str, title: str = "识别结果", parent=None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(
            """
            QWidget#panel { background: #232326; border: 1px solid #3d3d42; }
            QLabel#title { color: #ffffff; font: 600 12px 'Microsoft YaHei UI'; }
            QLabel#meta { color: #8b8b91; font: 11px 'Microsoft YaHei UI'; }
            QPlainTextEdit {
                background: #1a1a1d; color: #e8e8ea;
                border: 1px solid #3d3d42; border-radius: 6px;
                font: 12px 'Microsoft YaHei UI'; padding: 6px;
                selection-background-color: #e8443a;
            }
            QPushButton {
                background: #34343a; color: #e8e8ea; border: none;
                border-radius: 6px; padding: 6px 16px;
                font: 12px 'Microsoft YaHei UI';
            }
            QPushButton:hover { background: #44444c; }
            QPushButton#primary { background: #e8443a; color: #ffffff; }
            QPushButton#primary:hover { background: #f0554b; }
            QPushButton#close {
                background: transparent; color: #9a9aa0;
                font: 14px 'Microsoft YaHei UI'; padding: 0px;
                border-radius: 4px;
            }
            QPushButton#close:hover { background: #4a3030; color: #ffffff; }
            """
        )
        self.resize(540, 380)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        frame = QFrame(self)
        frame.setObjectName("panel")
        outer.addWidget(frame)

        lay = QVBoxLayout(frame)
        lay.setContentsMargins(14, 10, 14, 12)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(8)
        self._title = QLabel(title, frame)
        self._title.setObjectName("title")
        head.addWidget(self._title)
        head.addStretch(1)
        self._meta = QLabel("", frame)
        self._meta.setObjectName("meta")
        head.addWidget(self._meta)
        close_btn = QPushButton("✕", frame)
        close_btn.setObjectName("close")
        close_btn.setFixedSize(22, 22)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.close)
        head.addWidget(close_btn)
        lay.addLayout(head)

        self._edit = QPlainTextEdit(frame)
        self._edit.setPlainText(text)
        self._edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        lay.addWidget(self._edit, 1)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self._stat = QLabel("", frame)
        self._stat.setObjectName("meta")
        foot.addWidget(self._stat)
        foot.addStretch(1)
        self._copy_btn = QPushButton("复制全部", frame)
        self._copy_btn.setObjectName("primary")
        self._copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_btn.clicked.connect(self.copy_all)
        foot.addWidget(self._copy_btn)
        close2 = QPushButton("关闭", frame)
        close2.setCursor(Qt.CursorShape.PointingHandCursor)
        close2.clicked.connect(self.close)
        foot.addWidget(close2)
        lay.addLayout(foot)

        self._update_stat()
        self._drag_offset: QPoint | None = None
        self._edit.textChanged.connect(self._update_stat)

    # ---------- 行为 ----------

    def text(self) -> str:
        return self._edit.toPlainText()

    def copy_all(self) -> None:
        QApplication.clipboard().setText(self._edit.toPlainText())
        self._copy_btn.setText("已复制")
        self._stat.setText("已复制到剪贴板")

    def _update_stat(self) -> None:
        t = self._edit.toPlainText()
        self._stat.setText(f"{len(t)} 字符 · {t.count(chr(10)) + 1 if t else 0} 行")

    def show_centered(self) -> None:
        screen = QGuiApplication.screenAt(QGuiApplication.primaryScreen().geometry().center())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        self.move(geo.center().x() - self.width() // 2,
                  geo.center().y() - self.height() // 2)
        self.show()
        self.raise_()
        self.activateWindow()
        self._edit.setFocus()
        self._edit.selectAll()

    # ---------- 交互 ----------

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and e.position().y() < 44:
            self._drag_offset = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e) -> None:
        if self._drag_offset is not None and e.buttons() & Qt.MouseButton.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e: QKeyEvent) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(e)

    def closeEvent(self, e) -> None:
        self.closed.emit()
        super().closeEvent(e)