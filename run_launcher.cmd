@echo off
rem Start the JaL10n launcher. ASCII only (cmd reads files in the OEM codepage).
setlocal
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
if not exist "%~dp0.venv\Scripts\pythonw.exe" (
  echo Python environment not found. Run setup_windows.cmd first.
  pause
  exit /b 1
)
start "" "%~dp0.venv\Scripts\pythonw.exe" -m app.launcher %*
