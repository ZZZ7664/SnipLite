"""验证：在 MTA 工作线程中调用 WinRT OCR（主线程保持 Qt 的 STA）。"""
import asyncio
import os
import sys
import threading
import time

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPoint
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QApplication

result_box = {}


def make_image() -> QImage:
    img = QImage(720, 240, QImage.Format.Format_RGB32)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    p.setPen(QColor("#111111"))
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(26)
    p.setFont(f)
    p.drawText(QPoint(24, 50), "学生体质健康抽测成绩管理")
    p.drawText(QPoint(24, 100), "SnipLite OCR 测试 12345")
    p.drawText(QPoint(24, 150), "控件识别与截图功能")
    p.drawText(QPoint(24, 200), "混合 English 和数字 2026")
    p.end()
    return img


def to_png_bytes(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(ba)


async def ocr_bytes_async(data: bytes):
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError("没有可用的 OCR 语言包")

    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(data)
    await writer.store_async()
    await writer.flush_async()
    stream.seek(0)

    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    result = await engine.recognize_async(bitmap)
    return result


def worker(data: bytes):
    try:
        from winrt.runtime import ApartmentType, init_apartment
        init_apartment(ApartmentType.MULTI_THREADED)
    except Exception as e:
        print("init_apartment:", e, flush=True)
    try:
        res = asyncio.run(ocr_bytes_async(data))
        result_box["text"] = "\n".join(l.text for l in res.lines)
        result_box["lines"] = len(res.lines)
        result_box["ok"] = True
    except Exception as e:
        result_box["error"] = f"{type(e).__name__}: {e}"
        result_box["ok"] = False


def main():
    app = QApplication(sys.argv)  # noqa: F841
    img = make_image()
    img.save(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ocr_input.png"))
    data = to_png_bytes(img)

    t = threading.Thread(target=worker, args=(data,), daemon=True)
    t0 = time.perf_counter()
    t.start()
    t.join(timeout=25)
    dt = time.perf_counter() - t0

    if t.is_alive():
        print("FAIL 线程超时（OCR 挂起）")
        return 1
    print(f"耗时 {dt*1000:.0f} ms")
    if result_box.get("ok"):
        print("识别结果:")
        print(result_box["text"])
        print("行数:", result_box["lines"])
        return 0
    print("FAIL", result_box.get("error"))
    return 1


if __name__ == "__main__":
    sys.exit(main())