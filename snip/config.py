"""配置管理：读写 %APPDATA%/SnipLite/config.json"""
from __future__ import annotations

import json
import os
from pathlib import Path

APP_NAME = "SnipLite"
APP_TITLE = "SnipLite 截图贴图"
VERSION = "1.0.0"

CONFIG_DIR = Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME
CONFIG_PATH = CONFIG_DIR / "config.json"

DEFAULT_CONFIG = {
    # 全局热键
    "hotkey_capture": "F1",      # 开始截图
    "hotkey_pin": "F3",          # 把剪贴板图片贴到屏幕
    "hotkey_control": "Alt+X",   # 控件拾取：识别控件 / 截取控件 / 取文字
    # 行为
    "auto_copy": True,           # 回车/双击完成后自动复制到剪贴板
    "capture_delay_ms": 150,     # 截图前等待窗口隐藏的毫秒数
    "mask_alpha": 110,           # 选区外遮罩透明度(0-255)
    "mosaic_block": 12,          # 马赛克颗粒大小(逻辑像素)
    "default_color": "#f5222d",  # 标注默认颜色
    "stroke_width": 2,           # 描边宽度
    "font_size": 18,             # 文字工具字号
    # 贴图
    "pin_on_top": True,          # 贴图默认置顶
    "pin_shadow": True,          # 贴图带阴影
    "pin_hide_on_capture": True, # 截图时隐藏已有贴图
    "escape_global": True,       # 鼠标悬停贴图时 Esc 可直接关闭（全局监听）
    # OCR
    "ocr_auto_copy": True,       # OCR 完成后自动复制到剪贴板
    "ocr_show_panel": True,      # 识别后弹出结果面板
    # 保存
    "save_dir": str(Path.home() / "Pictures" / "SnipLite"),
    "save_format": "png",
    # 其他
    "show_hotkey_tip": True,     # 托盘气泡提示
}


class Config:
    def __init__(self) -> None:
        self.data: dict = dict(DEFAULT_CONFIG)
        self.load()

    def load(self) -> None:
        try:
            if CONFIG_PATH.exists():
                raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for k, v in raw.items():
                        if k in DEFAULT_CONFIG:
                            self.data[k] = v
        except Exception:
            pass

    def save(self) -> None:
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            CONFIG_PATH.write_text(
                json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except Exception:
            pass

    def __getitem__(self, key: str):
        return self.data.get(key, DEFAULT_CONFIG.get(key))

    def __setitem__(self, key: str, value) -> None:
        self.data[key] = value

    def get(self, key: str, default=None):
        return self.data.get(key, DEFAULT_CONFIG.get(key, default))


def ensure_save_dir(cfg: Config) -> Path:
    d = Path(cfg["save_dir"])
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:
        d = Path.home() / "Pictures"
        d.mkdir(parents=True, exist_ok=True)
    return d