# SnipLite — 轻量截图 / 贴图 / 文字识别工具

对标 **Snipaste** 的 Windows 截图贴图工具，并额外提供 **OCR 文字识别** 与 **UI 控件拾取**。Python + PySide6 实现，托盘常驻、全局热键、截图标注、贴图置顶。

![界面演示](docs/演示.png)

## 快速开始

**方式一：直接用打包好的程序**

双击 `dist/SnipLite.exe`，程序缩到托盘后台运行。

**方式二：源码运行**

```bat
启动SnipLite.bat
```

或手动：

```bat
pip install PySide6 uiautomation
pip install winrt-runtime winrt-Windows.Media.Ocr winrt-Windows.Foundation ^
    winrt-Windows.Foundation.Collections winrt-Windows.Graphics.Imaging ^
    winrt-Windows.Storage.Streams winrt-Windows.Globalization
python main.py
```

> 需要 Python 3.9+、PySide6 6.5+、Windows 10 1809 以上（OCR 依赖系统自带的 Windows.Media.Ocr）。

## 快捷键

| 操作 | 快捷键 |
| --- | --- |
| 开始截图 | 默认 `F1`（本机已设为 `Alt+C`） |
| 把剪贴板图片贴到屏幕 | `F3` |
| 控件拾取（截控件 / 取文字） | 默认 `Alt+X` |
| 取消截图 | `Esc` / 右键 |
| 复制并退出 | `Enter` / `Ctrl+C` / 双击选区 |
| 保存到文件 | `Ctrl+S` |
| 生成贴图 | `Ctrl+T` |
| 识别选区文字 | `Ctrl+O` |
| 撤销 / 重做 | `Ctrl+Z` / `Ctrl+Y` |
| 全屏作为选区 | `Ctrl+A` |
| 微调选区 | 方向键（`Shift` 加速 10px） |
| 切换工具 | `R` 矩形、`E` 椭圆、`A` 箭头、`P` 画笔、`H` 荧光笔、`T` 文字、`M` 马赛克、`N` 序号 |
| 贴图上识别文字 | 右键菜单 → 识别文字 |

三个全局热键都能在托盘「设置」里改成任意组合。

## 截图流程

1. 按截图热键，屏幕变暗，鼠标位置出现**像素放大镜**（显示坐标与颜色值）。
2. 按住左键拖动选区，松开后出现**工具条**和八个调整手柄。
3. 选区可拖动移动、拖边角改变大小，也能直接画标注。
4. 完成后按 `Enter` 复制、`Ctrl+S` 保存、`Ctrl+T` 贴图、`Ctrl+O` 识别文字。

标注工具支持：矩形、椭圆、箭头、画笔（平滑曲线）、荧光笔、文字（内联输入，回车确认）、马赛克（块状像素化）、序号（点击自动递增）。所有标注实时渲染，`Ctrl+Z` 逐笔撤销。

## 文字识别（OCR）

用 Windows 系统自带的 OCR 引擎（`Windows.Media.Ocr`），离线、无需联网、无需额外模型文件。

三个入口：

- 截图界面按 `Ctrl+O` 或点工具条的「识别文字」按钮 —— 识别当前选区。
- 贴图右键 →「识别文字」—— 识别贴图内容。
- 托盘菜单 →「识别剪贴板图片文字」—— 识别剪贴板里的图片。

识别结果会**自动复制到剪贴板**，同时弹出一个可编辑的面板（可修改后重新复制）。中文按字识别时不会插入多余空格，英文单词之间的空格会保留。实测 720×240 的图约 90ms。

![文字识别](docs/文字识别.png)

如果系统没装 OCR 语言包，托盘会提示「OCR 不可用」。

## 控件拾取

按 `Alt+X`（可在设置里改），进入控件拾取模式：屏幕变暗，鼠标下的 UI 控件被红框高亮，右上角显示控件信息（类型、类名、ID、位置尺寸、可读文本）。

| 操作 | 作用 |
| --- | --- |
| 移动鼠标 | 高亮悬停的控件 |
| **左键** | 截取该控件区域，复制到剪贴板 |
| `Ctrl+C` | 复制该控件内的文字 |
| `Ctrl+S` | 截取并另存为文件 |
| **滚轮** | 在控件层级中上下切换（选到父容器/子元素） |
| `Esc` / 右键 | 退出 |

![控件拾取](docs/控件拾取.png)

工作原理：基于 Windows UI Automation（UIA）拿到控件的边界矩形和文本。拾取窗口本身是**点击穿透**的（`WS_EX_TRANSPARENT`），否则 UIA 只能识别到遮罩自己；鼠标和按键由全局低级钩子（`WH_MOUSE_LL` / `WH_KEYBOARD_LL`）接管，且会吞掉左键/右键/滚轮，不会误操作下层程序。

文本提取按控件类型选择最合适的来源：按钮、链接、菜单项等取 `Name`（用户看到的文字），输入框、文档取 `ValuePattern` / `TextPattern`（实际内容），并对容器控件的内部 ID（如 `doc_editor`）做过滤。若控件没有任何可读文本（例如画布、图片），按 `Ctrl+C` 会自动改为**识别该控件区域的文字**。

## 贴图

- `Ctrl+T` 把当前选区贴到屏幕**原位置**；`F3` 把剪贴板里的图片贴出来。
- 拖动移动，**滚轮缩放**（任意倍率），**Ctrl+滚轮**调透明度。
- **双击**或 **Esc**（鼠标悬停在贴图上）关闭；右键有完整菜单。
- 右键菜单：复制、另存为、识别文字、缩放到 100%、适应屏幕、旋转 90°、水平/垂直翻转、透明度、置顶开关、边框、再截一张、关闭全部。
- 贴图默认置顶、带阴影、不抢焦点。

## 设置项

托盘右键 →「设置」：

- 截图 / 贴图 / 控件拾取热键
- 保存目录（默认 `图片\SnipLite`）
- 马赛克颗粒大小、描边宽度、文字字号、遮罩浓度
- 完成后自动复制、贴图置顶、贴图阴影、截图时隐藏已有贴图
- 鼠标悬停贴图时 Esc 关闭（默认开启，会装一个仅在贴图上生效的键盘监听）

配置文件：`%APPDATA%\SnipLite\config.json`。OCR 相关还有 `ocr_auto_copy`（识别后自动复制）、`ocr_show_panel`（识别后弹面板）。

## 目录结构

```
SnipLite/
├── main.py                 入口（--selftest 检查 OCR/UIA 依赖）
├── snip/
│   ├── app.py              托盘、热键、流程编排、设置对话框、OCR/控件动作
│   ├── overlay.py          截图遮罩：选区、放大镜、工具条、交互状态机
│   ├── pin.py              贴图浮窗
│   ├── shapes.py           八种标注图形的绘制
│   ├── ocr.py              Windows OCR 封装（MTA 线程 + asyncio）
│   ├── ocr_panel.py        识别结果面板
│   ├── uia.py              UI Automation 封装：控件查询、文本提取
│   ├── hooks.py            全局鼠标/键盘低级钩子
│   ├── control_picker.py   控件拾取窗口（点透 + 高亮 + 信息面板）
│   ├── icons.py            内置 SVG 图标（无外部资源依赖）
│   ├── winutil.py          全局热键、键盘钩子、Win32 封装
│   └── config.py           配置读写
├── tests/                  冒烟测试、端到端联调、性能基准
├── tools/make_icon.py      生成多尺寸 .ico
├── SnipLite.ico
└── dist/SnipLite.exe       打包产物
```

## 重新打包

```bat
pip install pyinstaller
pyinstaller --noconfirm --onefile --noconsole --name SnipLite ^
  --icon "C:\绝对路径\SnipLite.ico" --specpath build --workpath build\work ^
  --hidden-import uiautomation --collect-submodules comtypes ^
  --collect-submodules winrt ^
  --hidden-import winrt.windows.media.ocr ^
  --hidden-import winrt.windows.graphics.imaging ^
  --hidden-import winrt.windows.storage.streams ^
  --hidden-import winrt.windows.globalization ^
  --hidden-import winrt.windows.foundation ^
  --hidden-import winrt.windows.foundation.collections ^
  --hidden-import winrt.runtime ^
  main.py
```

> 图标必须写绝对路径——`--specpath build` 会让相对路径解析到 build 目录里，报 `FileNotFoundError`。

打包后自检：

```bat
dist\SnipLite.exe --selftest
type %APPDATA%\SnipLite\selftest.log
```

应输出 `ocr_available=True` / `uia_available=True`。

## 自测

```bat
python tests\smoke_test.py         :: 离屏渲染：图形、图标、热键解析、贴图窗口
python tests\e2e_full.py           :: 真实联调：截图→标注→复制→贴图→缩放→Esc 关闭
python tests\test_ocr_ctrl.py      :: OCR 识别质量 + 控件查询 + 面板/拾取层渲染
python tests\e2e_control.py X Y    :: 真实悬停某坐标 → 高亮 → Ctrl+C 取文字
python tests\e2e_control.py X Y shot :: 同上，左键截取控件
python tests\e2e_ocr_app.py        :: 应用层 OCR → 自动复制 → 结果面板
python tests\e2e_exe_picker.py     :: 打包后的 exe：Alt+X 弹出拾取层、Esc 退出
python tests\bench.py              :: 性能基准
```

`e2e_*.py` 会真实模拟鼠标键盘（几秒），运行期间不要动鼠标。

## 与 Snipaste 的差异

已实现的核心能力基本对齐：截图、贴图、放大镜取色、八种标注、贴图缩放/透明度/置顶/旋转翻转、托盘常驻、热键自定义。

超出 Snipaste 的部分：**OCR 文字识别**、**UI 控件拾取与控件内文字提取**。

尚未实现：

- 截图历史记录面板
- 贴图的边缘吸附与自动对齐
- 多屏混合 DPI 下的逐屏独立缩放（当前按主缩放比例统一换算）
- 滚动截图、录制 GIF
- 标注的二次编辑（画完即固定，只能撤销重画）