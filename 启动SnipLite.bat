@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem 优先用 py 启动器，其次退回 PATH 里的 python
set PY=python
where py >nul 2>nul && set PY=py -3

%PY% -c "import PySide6" 2>nul
if errorlevel 1 (
    echo 正在安装依赖 PySide6，请稍候...
    %PY% -m pip install PySide6 -i https://pypi.tuna.tsinghua.edu.cn/simple
)

start "" %PY% main.py