"""Windows UI Automation 封装：控件识别、层级导航、文本提取。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_available: bool | None = None
_error = ""
_auto = None

TEXT_LIMIT = 20000

# 这些控件的 Name 就是用户看到的文字
TYPE_PREFER_NAME = {
    "HyperlinkControl", "ButtonControl", "MenuItemControl", "TabItemControl",
    "ListItemControl", "CheckBoxControl", "RadioButtonControl", "TreeItemControl",
    "TextControl", "DataItemControl", "SplitButtonControl", "ImageControl",
}

# 容器类控件：Name 常是内部 ID（如 doc_editor），需要过滤
GENERIC_TYPES = {
    "GroupControl", "PaneControl", "CustomControl", "WindowControl",
    "UnknownControl", "ScrollBarControl",
}

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_IDENT_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.\-]*$")
_URL_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*://")


def _looks_like_url(s: str) -> bool:
    return bool(_URL_RE.match(s.strip()))


def _looks_like_identifier(s: str) -> bool:
    s = s.strip()
    return bool(s) and len(s) <= 48 and bool(_IDENT_RE.match(s))


def _valid_generic_name(name: str) -> bool:
    """容器控件的 Name 是否像正常文案而不是内部标识。"""
    if not name:
        return False
    if _CJK_RE.search(name):
        return True
    if " " in name:
        return True
    return not _looks_like_identifier(name)

TYPE_CN = {
    "ButtonControl": "按钮",
    "EditControl": "输入框",
    "TextControl": "文本",
    "DocumentControl": "文档",
    "HyperlinkControl": "链接",
    "ListItemControl": "列表项",
    "ListControl": "列表",
    "TreeItemControl": "树节点",
    "TreeControl": "树",
    "MenuItemControl": "菜单项",
    "MenuControl": "菜单",
    "MenuBarControl": "菜单栏",
    "TabItemControl": "标签页",
    "TabControl": "标签栏",
    "CheckBoxControl": "复选框",
    "RadioButtonControl": "单选框",
    "ComboBoxControl": "下拉框",
    "SliderControl": "滑块",
    "ProgressBarControl": "进度条",
    "ImageControl": "图片",
    "GroupControl": "分组",
    "PaneControl": "面板",
    "WindowControl": "窗口",
    "ToolBarControl": "工具栏",
    "TableControl": "表格",
    "DataItemControl": "数据项",
    "ScrollBarControl": "滚动条",
    "SpinnerControl": "数字框",
    "StatusBarControl": "状态栏",
    "TitleBarControl": "标题栏",
    "CustomControl": "自定义控件",
}


def _load():
    global _available, _error, _auto
    if _available is not None:
        return _available
    try:
        import uiautomation as auto

        try:
            auto.SetGlobalSearchTimeout(2.0)
        except Exception:
            pass
        _auto = auto
        _available = True
    except Exception as e:  # pragma: no cover
        _available = False
        _error = f"{type(e).__name__}: {e}"
    return _available


def available() -> bool:
    return _load()


def last_error() -> str:
    _load()
    return _error


@dataclass
class ControlInfo:
    control_type: str = ""
    type_cn: str = ""
    name: str = ""
    class_name: str = ""
    automation_id: str = ""
    rect: tuple[int, int, int, int] = (0, 0, 0, 0)  # 物理像素 l,t,r,b
    enabled: bool = True
    hwnd: int = 0
    text: str = ""
    text_source: str = ""

    @property
    def width(self) -> int:
        return max(0, self.rect[2] - self.rect[0])

    @property
    def height(self) -> int:
        return max(0, self.rect[3] - self.rect[1])

    def summary(self) -> str:
        label = self.type_cn or self.control_type or "控件"
        name = self.name or self.text or ""
        name = name.replace("\n", " ").strip()
        if len(name) > 40:
            name = name[:40] + "…"
        return f"{label} {name}".strip()


def control_at(x: int, y: int):
    """按物理屏幕坐标取最内层控件。"""
    if not _load():
        return None
    try:
        return _auto.ControlFromPoint(int(x), int(y))
    except Exception:
        return None


def control_from_handle(hwnd: int):
    if not _load():
        return None
    try:
        return _auto.ControlFromHandle(hwnd)
    except Exception:
        return None


def raw_rect(control) -> tuple[int, int, int, int]:
    try:
        r = control.BoundingRectangle
        if r is None:
            return (0, 0, 0, 0)
        return (int(r.left), int(r.top), int(r.right), int(r.bottom))
    except Exception:
        return (0, 0, 0, 0)


def _extract_text(control, ctype: str = "") -> tuple[str, str]:
    """按控件类型挑最像“给人看的文字”的来源。

    坑：链接控件的 ValuePattern 返回的是 URL，按钮/链接的 Name 才是显示文字。
    """
    name = ""
    try:
        name = control.Name or ""
    except Exception:
        pass

    prefer_name = ctype in TYPE_PREFER_NAME
    generic = ctype in GENERIC_TYPES or not ctype

    if prefer_name and name:
        return name[:TEXT_LIMIT], "Name"

    value = ""
    try:
        value = control.GetValuePattern().Value or ""
    except Exception:
        value = ""

    if value and not _looks_like_url(value):
        if not (generic and not _valid_generic_name(name) and _looks_like_identifier(value)):
            return value[:TEXT_LIMIT], "Value"

    try:
        doc = control.GetTextPattern().DocumentRange
        text = doc.GetText(TEXT_LIMIT)
        if text:
            return text[:TEXT_LIMIT], "Text"
    except Exception:
        pass

    if name and not (generic and not _valid_generic_name(name)):
        return name[:TEXT_LIMIT], "Name"

    try:
        legacy = control.GetLegacyIAccessiblePattern().Value
        if legacy:
            return legacy[:TEXT_LIMIT], "Legacy"
    except Exception:
        pass

    return "", ""


def describe(control, with_text: bool = True) -> ControlInfo:
    if control is None:
        return ControlInfo()
    info = ControlInfo()
    try:
        info.control_type = control.ControlTypeName or ""
    except Exception:
        pass
    info.type_cn = TYPE_CN.get(info.control_type, "")
    try:
        info.name = control.Name or ""
    except Exception:
        pass
    try:
        info.class_name = control.ClassName or ""
    except Exception:
        pass
    try:
        info.automation_id = control.AutomationId or ""
    except Exception:
        pass
    try:
        info.enabled = bool(control.IsEnabled)
    except Exception:
        pass
    try:
        info.hwnd = int(control.NativeWindowHandle or 0)
    except Exception:
        pass
    info.rect = raw_rect(control)
    if with_text:
        info.text, info.text_source = _extract_text(control, info.control_type)
    return info


def text_of(control, ctype: str = "") -> tuple[str, str]:
    if control is None:
        return "", ""
    return _extract_text(control, ctype)


def parent_of(control):
    if control is None:
        return None
    try:
        return control.GetParentControl()
    except Exception:
        return None


def children_of(control) -> list:
    if control is None:
        return []
    try:
        return list(control.GetChildren())
    except Exception:
        return []


def chain_of(control, depth: int = 8) -> list:
    """从当前控件向上取父链（含自身）。"""
    out = []
    node = control
    for _ in range(max(1, depth)):
        if node is None:
            break
        out.append(node)
        node = parent_of(node)
    return out


def is_descendant_point(control, x: int, y: int) -> bool:
    """point 是否落在控件矩形内（物理像素）。"""
    l, t, r, b = raw_rect(control)
    return l <= x <= r and t <= y <= b


# ---------- 附加信息（详情面板用） ----------

def process_name(hwnd: int) -> str:
    """根据窗口句柄取进程名与 PID。"""
    if not hwnd:
        return ""
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
        if not pid.value:
            return ""
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = ctypes.c_void_p
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not handle:
            return f"pid={pid.value}"
        try:
            kernel32.QueryFullProcessImageNameW.argtypes = [
                ctypes.c_void_p, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
            ]
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                import os as _os

                return f"{_os.path.basename(buf.value)} ({pid.value})"
            return f"pid={pid.value}"
        finally:
            kernel32.CloseHandle(ctypes.c_void_p(handle))
    except Exception:
        return ""


_PATTERN_IDS = [
    (10000, "Invoke"), (10001, "Selection"), (10002, "Value"),
    (10003, "RangeValue"), (10004, "Scroll"), (10005, "ExpandCollapse"),
    (10006, "Grid"), (10007, "GridItem"), (10008, "SelectionItem"),
    (10009, "Dock"), (10010, "Table"), (10011, "TableItem"),
    (10012, "Text"), (10013, "Toggle"), (10014, "Transform"),
    (10015, "Window"), (10017, "LegacyIAccessible"),
]


def patterns(control) -> list[str]:
    """该控件支持的 UIA 模式名。"""
    if control is None:
        return []
    out: list[str] = []
    for pid, name in _PATTERN_IDS:
        try:
            # uiautomation 对不支持的模式返回 None，而不是抛异常
            if control.GetPattern(pid) is not None:
                out.append(name)
        except Exception:
            continue
    return out


def chain_text(control, depth: int = 6) -> str:
    """把父链拼成 Path > 形式的字符串。"""
    parts: list[str] = []
    node = control
    for _ in range(depth):
        if node is None:
            break
        try:
            label = node.ControlTypeName or "?"
        except Exception:
            label = "?"
        try:
            name = (node.Name or "").strip().replace("\n", " ")
        except Exception:
            name = ""
        if name and len(name) <= 24:
            parts.append(f"{label[:-7] if label.endswith('Control') else label}:{name}")
        else:
            parts.append(label[:-7] if label.endswith("Control") else label)
        node = parent_of(node)
    return " › ".join(parts)