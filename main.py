"""SnipLite 启动入口。

用法：
    python main.py          正常启动（托盘常驻）
    python main.py --debug  前台运行并打印日志
"""
from __future__ import annotations

import sys
import traceback

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from snip.app import SnipLiteApp
from snip.config import APP_NAME


def excepthook(exc_type, exc_value, exc_tb) -> None:
    msg = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    print(msg, file=sys.stderr)
    try:
        QMessageBox.critical(None, f"{APP_NAME} 出错了", msg[-1500:])
    except Exception:
        pass


def selftest() -> int:
    """诊断模式：检查 OCR / 控件识别依赖是否可用，结果写入日志文件。"""
    import os
    from pathlib import Path

    lines = []
    try:
        from snip import ocr as ocr_mod

        lines.append(f"ocr_available={ocr_mod.available()}")
        lines.append(f"ocr_language={ocr_mod.language()}")
        lines.append(f"ocr_error={ocr_mod.last_error()}")
    except Exception as e:
        lines.append(f"ocr_import_error={type(e).__name__}: {e}")
    try:
        from snip import uia

        lines.append(f"uia_available={uia.available()}")
        lines.append(f"uia_error={uia.last_error()}")
    except Exception as e:
        lines.append(f"uia_import_error={type(e).__name__}: {e}")

    out = Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME / "selftest.log"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception:
        pass
    return 0


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    sys.excepthook = excepthook
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName("SnipLite")
    app.setQuitOnLastWindowClosed(False)

    from snip.icons import app_icon
    app.setWindowIcon(app_icon())

    snip = SnipLiteApp(app)  # noqa: F841  保持引用，防止被回收
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())