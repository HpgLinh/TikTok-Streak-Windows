@echo off
setlocal
chcp 65001 >nul
set "APPDIR=%LOCALAPPDATA%\TikTokStreak"
if not exist "%APPDIR%\.public-install" (
  echo Hay chay Setup.cmd truoc.
  pause
  exit /b 1
)
cd /d "%APPDIR%" || exit /b 1
".venv\Scripts\python.exe" -X utf8 "menu.py"
if errorlevel 1 pause
