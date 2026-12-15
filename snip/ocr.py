"""Windows 内置 OCR（Windows.Media.Ocr）封装。

要点：WinRT 的异步回调需要 COM 消息泵，而 Qt 主线程是 STA 且没有泵，
因此识别放在独立 MTA 线程里跑 asyncio，再用信号把结果送回主线程。
"""
from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass, field

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, Signal
from PySide6.QtGui import QImage

_available: bool | None = None
_language: str = ""
_last_error: str = ""


@dataclass
class OcrLine:
    text: str
    rect: tuple[float, float, float, float]  # 相对输入图像的物理像素 (l, t, r, b)


@dataclass
class OcrResult:
    text: str = ""
    lines: list[OcrLine] = field(default_factory=list)
    image_size: tuple[int, int] = (0, 0)


def _probe() -> tuple[bool, str]:
    """检测 OCR 是否可用，返回 (可用, 语言标签)。"""
    global _available, _language, _last_error
    if _available is not None:
        return _available, _language
    try:
        from winrt.windows.media.ocr import OcrEngine

        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            _available = False
            _last_error = "系统未安装 OCR 语言包"
        else:
            _available = True
            try:
                _language = str(engine.recognizer_language.language_tag)
            except Exception:
                _language = ""
    except Exception as e:  # pragma: no cover
        _available = False
        _last_error = f"{type(e).__name__}: {e}"
    return _available, _language


def available() -> bool:
    return _probe()[0]


def language() -> str:
    return _probe()[1]


def last_error() -> str:
    _probe()
    return _last_error


def image_to_png(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(ba)


async def _recognize_async(data: bytes):
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError("系统未安装可用的 OCR 语言包")

    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(data)
    await writer.store_async()
    await writer.flush_async()
    stream.seek(0)

    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    return await engine.recognize_async(bitmap)


def _assemble_line(line) -> str:
    """按单词间距拼装一行：中文单字之间不加空格，英文单词之间保留空格。"""
    parts: list[str] = []
    prev = None
    for word in line.words:
        try:
            r = word.bounding_rect
        except Exception:
            r = None
        if r is not None and prev is not None:
            gap = r.x - (prev.x + prev.width)
            height = max(r.height, prev.height, 1.0)
            if gap > height * 0.4:
                parts.append(" ")
        parts.append(word.text)
        prev = r
    return "".join(parts)


def _convert(result) -> OcrResult:
    lines: list[OcrLine] = []
    texts: list[str] = []
    for line in result.lines:
        text = _assemble_line(line)
        if not text:
            continue
        texts.append(text)
        rect = (0.0, 0.0, 0.0, 0.0)
        try:
            words = list(line.words)
            if words:
                rects = [w.bounding_rect for w in words]
                left = min(r.x for r in rects)
                top = min(r.y for r in rects)
                right = max(r.x + r.width for r in rects)
                bottom = max(r.y + r.height for r in rects)
                rect = (left, top, right, bottom)
        except Exception:
            pass
        lines.append(OcrLine(text=text, rect=rect))
    return OcrResult(text="\n".join(texts), lines=lines)


class OcrWorker(QObject):
    """在后台线程做识别，结果通过信号回到主线程。"""

    finished = Signal(object)  # OcrResult
    failed = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._busy = False

    @property
    def busy(self) -> bool:
        return self._busy

    def recognize(self, img: QImage) -> bool:
        if self._busy or img is None or img.isNull():
            return False
        if not available():
            self.failed.emit(last_error() or "OCR 不可用")
            return False
        self._busy = True
        png = image_to_png(img)
        size = (img.width(), img.height())
        threading.Thread(target=self._run, args=(png, size), daemon=True).start()
        return True

    def _run(self, png: bytes, size: tuple[int, int]) -> None:
        try:
            from winrt.runtime import ApartmentType, init_apartment

            try:
                init_apartment(ApartmentType.MULTI_THREADED)
            except Exception:
                pass
            result = asyncio.run(_recognize_async(png))
            out = _convert(result)
            out.image_size = size
            self._busy = False
            self.finished.emit(out)
        except Exception as e:  # pragma: no cover
            self._busy = False
            self.failed.emit(f"{type(e).__name__}: {e}")