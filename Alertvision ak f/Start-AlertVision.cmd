@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\Start-AlertVision.ps1"
if errorlevel 1 (
  echo.
  echo AlertVision could not start. Please read the message above.
  pause
)
