@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo Create .venv and install requirements and PyInstaller first.
  exit /b 1
)
".venv\Scripts\python.exe" scripts\build_windows.py
exit /b %errorlevel%
