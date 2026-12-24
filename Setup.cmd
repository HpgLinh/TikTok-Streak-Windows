@echo off
setlocal
cd /d "%~dp0" || exit /b 1
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0setup.ps1"
if errorlevel 1 (
  echo Cai dat chua hoan tat. Xem muc Khac phuc trong README.md.
  pause
  exit /b 1
)
call "%~dp0TikTokStreak.cmd"
