@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Python environment missing. Follow the Windows instructions in README.md.
  pause
  exit /b 1
)
start "" /wait ".venv\Scripts\pythonw.exe" "main.py"
if errorlevel 1 (
  echo Yuanyuan failed to start. Check data\logs or run .venv\Scripts\python.exe main.py
  pause
  exit /b 1
)
