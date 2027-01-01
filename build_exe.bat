@echo off
chcp 65001 >nul
cd /d %~dp0
python -m pip install --upgrade pyinstaller
python -m PyInstaller --noconfirm --onedir --name LocClone --add-data "web;web" server.py
echo.
echo 打包完成: dist\LocClone\LocClone.exe （data 目录会在 exe 旁自动生成/使用）
pause
