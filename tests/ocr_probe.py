"""验证 Windows 内置 OCR：QImage -> PNG 字节 -> WinRT 流 -> 识别。"""
import asyncio
import os
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QApplication

from winrt.windows.graphics.imaging import BitmapDecoder
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream


def make_image() -> QImage:
    img = QImage(700, 240, QImage.Format.Format_RGB32)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    p.setPen(QColor("#111111"))
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(26)
    p.setFont(f)
    p.drawText(QPoint(24, 50), "学生体质健康抽测成绩管理")
    p.drawText(QPoint(24, 100), "SnipLite OCR 测试 12345")
    p.drawText(QPoint(24, 150), "控件识别与截图功能")
    p.setPen(QColor("#c0392b"))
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


async def ocr_image(img: QImage) -> str:
    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError("没有可用的 OCR 语言包")

    data = to_png_bytes(img)
    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(data)
    await writer.store_async()
    await writer.flush_async()
    stream.seek(0)

    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    result = await engine.recognize_async(bitmap)
    lines = [line.text for line in result.lines]
    return "\n".join(lines), result


def main():
    app = QApplication(sys.argv)  # noqa: F841
    img = make_image()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ocr_input.png")
    img.save(out)

    print("可用语言:",
          [str(x) for x in OcrEngine.available_recognizer_languages] if hasattr(
              OcrEngine, "available_recognizer_languages") else "n/a")
    text, result = asyncio.run(ocr_image(img))
    print("识别结果:")
    print(text)
    print(f"\n行数={len(result.lines)} 角度={result.text_angle}")
    for line in result.lines[:3]:
        r = line.words[0].bounding_rect if line.words else None
        print("  line:", line.text, "| first word rect:", r)


if __name__ == "__main__":
    main()