@echo off
chcp 65001 >nul
cd /d "%~dp0"

set PY="C:\Users\ZZZ7664\AppData\Local\Programs\Python\Python313\python.exe"
if not exist %PY% set PY=python

%PY% -c "import PySide6" 2>nul
if errorlevel 1 (
    echo 正在安装依赖 PySide6，请稍候...
    %PY% -m pip install PySide6 -i https://pypi.tuna.tsinghua.edu.cn/simple
)

start "" %PY% main.py