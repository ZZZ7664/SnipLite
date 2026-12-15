"""验证 UI Automation 在 Qt 进程中的可用性、性能与文本提取方式。"""
import sys
import time

from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)

import uiautomation as auto

print("uiautomation 导入完成")


def desc(c):
    try:
        rect = c.BoundingRectangle
        r = (rect.left, rect.top, rect.right, rect.bottom) if rect else None
    except Exception as e:
        r = f"err {e}"
    return {
        "type": c.ControlTypeName,
        "name": (c.Name or "")[:50],
        "class": (c.ClassName or "")[:40],
        "auto_id": (c.AutomationId or "")[:40],
        "rect": r,
    }


pt = auto.GetCursorPos()
print("cursor:", pt)
if hasattr(pt, "x"):
    px, py = pt.x, pt.y
else:
    px, py = pt[0], pt[1]

# 单次调用耗时
t0 = time.perf_counter()
c = auto.ControlFromPoint(px, py)
dt = (time.perf_counter() - t0) * 1000
print(f"ControlFromPoint 单次 {dt:.1f} ms")
print("命中:", desc(c))

# 连续 20 次耗时（评估跟随鼠标的可行性）
t0 = time.perf_counter()
for _ in range(20):
    auto.ControlFromPoint(px, py)
dt20 = (time.perf_counter() - t0) * 1000
print(f"连续 20 次共 {dt20:.0f} ms，平均 {dt20/20:.1f} ms/次")

# 向上遍历父链，看层级结构
print("\n父链:")
node = c
for i in range(6):
    if node is None:
        break
    d = desc(node)
    print(f"  L{i}: {d['type']:<22} name={d['name']!r} class={d['class']!r} id={d['auto_id']!r}")
    try:
        node = node.GetParentControl()
    except Exception:
        break

# 文本提取能力
print("\n文本模式:")
for pattern_name, getter in (
    ("Value", lambda x: x.GetValuePattern().Value),
    ("Text", lambda x: x.GetTextPattern().DocumentRange.GetText(400)),
    ("Name", lambda x: x.Name),
):
    try:
        val = getter(c)
        print(f"  {pattern_name}: {(val or '')[:80]!r}")
    except Exception as e:
        print(f"  {pattern_name}: 不可用 ({type(e).__name__})")

# 子控件抽样
try:
    kids = c.GetChildren()
    print(f"\n子控件数: {len(kids)}")
    for k in kids[:5]:
        d = desc(k)
        print(f"  {d['type']:<20} {d['name']!r}")
except Exception as e:
    print("GetChildren 失败:", e)