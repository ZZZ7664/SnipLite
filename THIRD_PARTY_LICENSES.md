# 第三方依赖许可

SnipLite 自身以 MIT 许可证发布（见 `LICENSE`）。它依赖以下第三方组件，分发源码或打包好的程序时需一并遵守这些组件的许可证。

| 组件 | 用途 | 许可证 | 项目地址 |
| --- | --- | --- | --- |
| PySide6 | Qt 界面绑定 | LGPL-3.0（或商业许可） | https://pypi.org/project/PySide6/ |
| uiautomation | UI Automation 封装，控件识别 | Apache-2.0 | https://github.com/yinkaisheng/Python-UIAutomation-for-Windows |
| comtypes | COM 接口绑定（uiautomation 依赖） | MIT | https://pypi.org/project/comtypes/ |
| winrt-runtime | Windows Runtime 绑定 | MIT | https://pypi.org/project/winrt-runtime/ |
| winrt-Windows.Media.Ocr 等 | 调用系统 OCR 引擎 | MIT | https://pypi.org/project/winrt-Windows.Media.Ocr/ |
| PyInstaller | 打包工具（仅构建期） | GPL-2.0 附例外条款 | https://pyinstaller.org/ |

## 关于 PySide6 与 LGPL

PySide6 采用 LGPL-3.0。用 PyInstaller 打成单文件 exe 时，Qt 的二进制被一起打包，这属于再分发，需要满足 LGPL 的几点要求：

- 随程序提供 LGPL-3.0 全文，以及所用 Qt/PySide6 的版本信息（本仓库打包使用的是 PySide6 6.10.2）。
- 说明用户有权替换 Qt 库：源码运行方式天然满足；分发 exe 时，应在发布页说明可通过安装 Python 与 PySide6 后运行源码来使用不同版本的 Qt。
- 不对 Qt 库做闭源修改。本仓库只调用 PySide6 的公开接口，没有改动 Qt 源码。

如果不想承担这些义务，可以向 Qt 公司购买商业许可。

## 系统组件

文字识别调用的是 Windows 自带的 `Windows.Media.Ocr`，控件识别调用的是系统 `UIAutomation`。这两者随 Windows 提供，不随本程序分发，使用它们不涉及第三方代码的再分发。

## 与 Snipaste 的关系

SnipLite 是独立实现：代码、界面布局、图标（`snip/icons.py` 里的 SVG 与 `tools/make_icon.py` 生成的 .ico）均为本仓库自行编写和绘制，没有使用 Snipaste 的程序文件、图标、截图或文案，也没有对其进行反编译或资源提取。

两者在交互习惯上有相似之处（例如截图后出现工具条、八个调整手柄、`Tab` 切换控件识别），这类操作方式和快捷键属于功能层面的通用设计，不构成对代码或美术资源的复制。

README 中的功能对比只是客观描述差异，用于说明本项目的取舍。Snipaste 是其权利人持有的商标，本项目与 Snipaste 的作者和发行方没有任何关联、合作或背书关系。