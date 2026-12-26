@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" launch_chrome.py
) else (
  echo Please complete the Windows setup in README.md first.
  pause
  exit /b 1
)
if errorlevel 1 pause
