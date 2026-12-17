"""设置里的热键框：键盘组合、Tab、鼠标侧键都能录，Esc 取消。"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from snip.app import SettingsDialog  # noqa: E402
from snip.config import Config  # noqa: E402

app = QApplication(sys.argv)
cfg = Config()
dlg = SettingsDialog(cfg)
dlg.show()
QTest.qWait(250)

ed = dlg.ed_capture
rows = []


def begin() -> None:
    QTest.mouseClick(ed, Qt.MouseButton.LeftButton)
    QTest.qWait(40)


def send_mouse(btn) -> None:
    ev = QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(5, 5),
                     ed.mapToGlobal(QPoint(5, 5)),
                     btn, btn, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(ed, ev)
    QTest.qWait(40)


rows.append((f"初始显示配置值 {ed.text()}", ed.text() == str(cfg["hotkey_capture"])))

begin()
rows.append(("点击进入录制", "按下" in ed.text()))

QTest.keyClick(ed, Qt.Key.Key_K, Qt.KeyboardModifier.ControlModifier
               | Qt.KeyboardModifier.AltModifier)
QTest.qWait(50)
rows.append((f"录 Ctrl+Alt+K 得到 {ed.value()}", ed.value() == "Ctrl+Alt+K"))

begin()
QTest.keyClick(ed, Qt.Key.Key_F, Qt.KeyboardModifier.AltModifier)
QTest.qWait(30)
rows.append((f"录 Alt+F 得到 {ed.value()}", ed.value() == "Alt+F"))

begin()
send_mouse(Qt.MouseButton.BackButton)
rows.append((f"录侧键1 得到 {ed.value()} / 显示 {ed.text()}",
             ed.value() == "XButton1" and ed.text() == "鼠标侧键1"))

begin()
send_mouse(Qt.MouseButton.ForwardButton)
rows.append((f"录侧键2 得到 {ed.value()}", ed.value() == "XButton2"))

begin()
QTest.keyClick(ed, Qt.Key.Key_Tab)
QTest.qWait(40)
rows.append((f"录 Tab 得到 {ed.value()}", ed.value() == "Tab"))

begin()
before = ed.value()
QTest.keyClick(ed, Qt.Key.Key_Escape)
QTest.qWait(40)
rows.append((f"Esc 取消保留原值 {ed.value()}", ed.value() == before))

rows.append(("取值能进配置", dlg.values()["hotkey_capture"] == ed.value()))

ok = True
for name, val in rows:
    ok = ok and bool(val)
    print(f"{'PASS' if val else 'FAIL'}  {name}")
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)