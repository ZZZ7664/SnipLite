# SnipLite

Windows 上的截图贴图工具，用 Python + PySide6 写成。除了常规的截图标注和贴图置顶，还带两个附加能力：系统 OCR 文字识别，以及基于 UI Automation 的控件识别。程序常驻托盘，靠全局热键唤起。

![界面演示](docs/演示.png)

## 环境要求

- Windows 10 1809 或更高（OCR 用的是系统自带的 `Windows.Media.Ocr`，更老的系统没有这个组件）
- Python 3.9 以上，PySide6 6.5 以上
- 建议装中文 OCR 语言包，否则文字识别不可用

## 安装与运行

```bat
git clone https://github.com/ZZZ7664/SnipLite.git
cd SnipLite
pip install PySide6 uiautomation
pip install winrt-runtime winrt-Windows.Media.Ocr winrt-Windows.Foundation ^
    winrt-Windows.Foundation.Collections winrt-Windows.Graphics.Imaging ^
    winrt-Windows.Storage.Streams winrt-Windows.Globalization
python main.py
```

`PySide6` 和 `uiautomation` 是必需的，缺了程序起不来。`winrt-*` 系列只影响 OCR，没装的话文字识别相关入口会提示不可用，截图和贴图仍能正常用。

启动后没有主窗口，程序缩在托盘里。**左键单击托盘图标直接开始截图，右键打开菜单**（菜单里会显示当前截图/贴图热键，改完设置即时刷新）。第一次运行会自动生成配置文件 `%APPDATA%\SnipLite\config.json`。

检查 OCR 和 UIA 是否可用：

```bat
python main.py --selftest
type %APPDATA%\SnipLite\selftest.log
```

日志里 `ocr_available` 和 `uia_available` 为 `True` 表示两项能力就绪。

## 快捷键

| 操作 | 快捷键 |
| --- | --- |
| 开始截图 | `F1`（可在设置里改） |
| 把剪贴板图片贴到屏幕 | `F3` |
| 截图界面里切换控件识别 | `Tab` |
| 取消截图 | `Esc` / 右键 |
| 复制并退出 | `Enter` / `Ctrl+C` / 双击选区 |
| 保存到文件 | `Ctrl+S` |
| 生成贴图 | `Ctrl+T` |
| 识别选区文字 | `Ctrl+O` |
| 撤销 / 重做 | `Ctrl+Z` / `Ctrl+Y` |
| 全屏作为选区 | `Ctrl+A` |
| 复制鼠标处颜色并退出 | `C`（按当前 RGB/HEX 格式复制到剪贴板，随后关闭截图） |
| 切换颜色格式 | `Shift`（RGB / HEX；选区完成后用顶部浮层提示） |
| 移动鼠标微操 | 截图/取色时方向键按屏幕物理像素移动光标（普通 1px，按住 `Shift` 10px；拖选时选区终点同步移动） |
| 微调已完成选区 | 选区完成后方向键移动选区，按住 `Shift` 每次 10px |
| 切换标注工具 | `R` 矩形、`E` 椭圆、`A` 箭头、`P` 画笔、`H` 荧光笔、`T` 文字、`M` 马赛克、`N` 序号 |
| 识别贴图上的文字 | 贴图右键菜单 |

截图和贴图这两个全局热键都能在托盘「设置」里改成任意组合，包括鼠标侧键（设置里点一下热键框，直接按侧键即可录成「鼠标侧键1/侧键2」）。控件识别不占用独立热键，在截图界面按 `Tab` 进入、再按 `Tab` 退出。

## 截图

1. 按下截图热键，屏幕变暗，鼠标位置显示像素放大镜（含坐标、色块和颜色值）。按 `C` 会把鼠标处颜色复制到剪贴板并直接退出截图；按 `Shift` 在 `RGB`（`255, 0, 128`）和 `HEX`（`#FF0080`）之间切换，拖出选区后切换会在屏幕顶部显示当前格式浮层。
2. 按住左键拖出选区，松开后出现工具条和八个调整手柄。
3. 拖动选区内部可以整体移动，拖边缘和四角可以改大小；此时鼠标形状会跟着变化。
4. 按 `Enter` 复制、`Ctrl+S` 保存、`Ctrl+T` 贴图、`Ctrl+O` 识别文字。
5. 想截某个界面控件，按 `Tab` 进入控件识别，鼠标悬停会自动高亮控件，单击即可把它变成选区。

界面左下角有一块快捷键提示，列出当前状态下能用的操作。鼠标移到提示上它会自动隐藏，让开下面的内容，挪开后再出现。提示是画在遮罩上的浮层，不会进入截图结果。

标注工具包括矩形、椭圆、箭头、画笔（平滑曲线）、荧光笔、文字（在画布上直接输入，回车确认）、马赛克和序号（每次点击自动加一）。所有标注实时渲染，`Ctrl+Z` 逐笔撤销，撤销后序号会接着已有的最大编号继续，不会跳号。

## 文字识别

识别走系统 OCR 引擎，离线运行，不需要联网也不需要下载模型文件。

三个入口：

- 截图界面按 `Ctrl+O`，或点工具条上的「识别文字」，识别当前选区；
- 贴图上右键选择「识别文字」，识别贴图内容；
- 托盘菜单里的「识别剪贴板图片文字」。

识别结果会自动复制到剪贴板，同时弹出结果面板，可以在面板里改完再复制。中文识别按字切分、不插多余空格，英文单词间的空格保留。

![文字识别](docs/文字识别.png)

如果系统缺少 OCR 语言包，托盘会提示 OCR 不可用。

## 控件识别

在截图界面按 `Tab` 进入。遮罩让位后，鼠标下的 UI 控件会被红框标出，控件名和尺寸显示在框上方，屏幕底部有一行操作提示。再按 `Tab` 回到普通选区，两种模式共用同一套截图流程，选中之后照样可以标注、复制、贴图。

| 操作 | 作用 |
| --- | --- |
| 移动鼠标 | 高亮悬停的控件 |
| 单击 / `Enter` | 把该控件变成截图选区 |
| `Ctrl+C` | 复制该控件内的文字 |
| `Ctrl+A` | 回到选区模式并选中整屏 |
| 右键 | 查看当前控件的详细信息 |
| 滚轮 | 在控件层级中切换（父容器与子元素之间） |
| `Tab` / `Esc` | 回到选区 / 退出截图 |

右键面板里列出控件类型、类名、自动化 ID、所属进程、坐标尺寸、支持的 UIA 模式和父链。面板打开时高亮会固定住，方便边看边复制。

![控件识别](docs/控件识别.png)

实现上有几个绕不开的点，改动相关代码前值得知道：

- UIA 的 `ElementFromPoint` 会跳过点击穿透窗口，所以高亮层带 `WS_EX_TRANSPARENT`；鼠标和按键由全局低级钩子（`WH_MOUSE_LL` / `WH_KEYBOARD_LL`）接管，左键、右键、滚轮都会被吞掉，不会误操作下层程序。
- 普通截图遮罩是不透明置顶窗口，盖着屏幕时 UIA 只能识别到遮罩本身；而给不透明窗口手工加 `WS_EX_LAYERED` 会让 Qt 的合成失效。所以控件模式的做法是遮罩临时隐藏，另开一个透明高亮层，视觉上看起来还是同一套界面。
- 文本来源按控件类型选择：按钮、链接、菜单项取 `Name`，输入框和文档取 `ValuePattern` / `TextPattern`，容器控件的内部 ID（如 `doc_editor`）会被过滤掉。控件没有任何可读文本时（画布、图片等），`Ctrl+C` 会改为对该区域跑一次 OCR。

## 贴图

- `Ctrl+T` 把当前选区原位贴到屏幕上，`F3` 把剪贴板里的图片贴出来。
- 拖动移动，滚轮缩放（任意倍率），`Ctrl+滚轮` 调透明度。
- 双击关闭，或者在鼠标悬停时按 `Esc`；右键有完整菜单。
- 菜单项：复制、另存为、识别文字、缩放到 100%、适应屏幕、旋转 90°、水平/垂直翻转、透明度、置顶开关、边框、再截一张、关闭全部。
- 默认置顶、带阴影、不抢焦点。

## 配置

托盘右键进入「设置」，可以调整截图与贴图热键（键盘组合或鼠标侧键）、保存目录（默认 `图片\SnipLite`）、马赛克颗粒大小、描边宽度、文字字号、遮罩浓度，以及完成后是否自动复制、贴图是否置顶和带阴影、截图时是否隐藏已有贴图、鼠标悬停贴图时 `Esc` 是否关闭贴图等开关。

鼠标侧键在配置里存成 `XButton1` / `XButton2`（对应后退键、前进键），被绑定成热键的那一侧会被程序吞掉，不再触发浏览器的前进后退。

配置文件是 `%APPDATA%\SnipLite\config.json`，也可以直接编辑。OCR 相关的两个键没有进设置界面：`ocr_auto_copy`（识别后自动复制）和 `ocr_show_panel`（识别后弹面板）。

## 目录结构

```
SnipLite/
├── main.py                 入口，--selftest 检查 OCR/UIA 依赖
├── snip/
│   ├── app.py              托盘、热键、流程编排、设置对话框
│   ├── overlay.py          截图遮罩：选区、放大镜、工具条、交互状态机
│   ├── control_overlay.py  控件识别层：透明点透窗口、高亮、层级切换
│   ├── control_info.py     控件详情面板
│   ├── pin.py              贴图浮窗
│   ├── shapes.py           八种标注图形的绘制
│   ├── ocr.py              Windows OCR 封装
│   ├── ocr_panel.py        识别结果面板
│   ├── uia.py              UI Automation 封装：控件查询、文本提取、父链
│   ├── hooks.py            全局鼠标与键盘低级钩子
│   ├── icons.py            内置 SVG 图标
│   ├── winutil.py          全局热键、Win32 封装
│   └── config.py           配置读写
├── tests/                  冒烟测试、端到端联调、性能基准
├── tools/make_icon.py      生成多尺寸 .ico
└── SnipLite.ico
```

## 打包

```bat
pip install pyinstaller
pyinstaller --noconfirm --onefile --noconsole --name SnipLite ^
  --icon "C:\path\to\SnipLite.ico" --specpath build --workpath build\work ^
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

`--icon` 必须写绝对路径。因为同时用了 `--specpath build`，相对路径会被解析到 build 目录里，导致找不到图标。

产物在 `dist\SnipLite.exe`。打完可以自检一次：

```bat
dist\SnipLite.exe --selftest
type %APPDATA%\SnipLite\selftest.log
```

## 测试

```bat
python tests\smoke_test.py           :: 离屏渲染：图形、图标、热键解析、贴图窗口
python tests\e2e_full.py             :: 截图→标注→复制→贴图→缩放→Esc 关闭
python tests\test_ocr_ctrl.py        :: OCR 识别质量、控件查询、面板渲染
python tests\e2e_ctrl_pick.py        :: Tab 进控件识别，单击选中控件
python tests\e2e_ctrl_mode.py X Y    :: 高亮、Ctrl+C 取字、右键详情、单击选中
python tests\e2e_ocr_app.py          :: 应用层 OCR、自动复制、结果面板
python tests\verify_coords.py        :: 预览与导出坐标一致性
python tests\diag_cursor_undo.py     :: 选区手柄光标形状、序号撤销计数
python tests\test_help_panel.py      :: 左下角提示的位置、悬停隐藏
python tests\test_hotkey_edit.py     :: 热键框录制键盘组合与鼠标侧键
python tests\test_mouse_hotkey.py    :: 侧键全局钩子（会真实发送侧键事件）
python tests\bench.py                :: 性能基准
```

`e2e_*.py` 会真实模拟鼠标和键盘，运行的那几秒里不要动鼠标。

## 与 Snipaste 的差异

本项目是独立实现，与 Snipaste 的作者和发行方没有任何关联，也没有使用它的程序文件、图标或文案；下面只是功能层面的客观对比，Snipaste 是其权利人持有的商标。

截图、贴图、放大镜取色、八种标注、贴图缩放与透明度、托盘常驻、热键自定义这些已经对齐。多出来的是 OCR 文字识别，以及控件识别里的右键详情面板和层级切换。

暂未实现：

- 截图历史记录面板
- 贴图的边缘吸附与自动对齐
- 多屏混合 DPI 下按屏独立换算（目前统一按主屏缩放比例）
- 滚动截图、录制 GIF
- 标注的二次编辑（画完即固定，只能撤销重画）

## 许可证

MIT，见 [LICENSE](LICENSE)。

第三方组件的许可证（PySide6 的 LGPL-3.0、uiautomation 的 Apache-2.0 等）以及分发打包程序时的注意事项，见 [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)。