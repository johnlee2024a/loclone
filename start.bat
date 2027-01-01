@echo off
chcp 65001 >nul
cd /d %~dp0
where python >nul 2>nul || (echo 未找到 Python，请先安装 Python 3.10+ 并勾选 Add to PATH & pause & exit /b)
start "" http://127.0.0.1:19931
python server.py
pause
