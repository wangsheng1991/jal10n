@echo off
rem Run the synthetic end-to-end demo (fake game window -> OCR -> translate -> overlay). ASCII only.
setlocal
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
if exist "%~dp0.venv\Scripts\python.exe" (
  set "PY=%~dp0.venv\Scripts\python.exe"
) else (
  set "PY=python"
)
"%PY%" -m app.demo --gpu --out out %*
