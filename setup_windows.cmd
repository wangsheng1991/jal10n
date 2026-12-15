@echo off
rem One-time setup for a fresh Windows machine (Python 3.10+ x64 required).
rem Creates .venv, installs dependencies and downloads the offline model packs.
setlocal
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
where py >nul 2>nul
if %errorlevel%==0 (
  set "PYCMD=py -3"
) else (
  set "PYCMD=python"
)
if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Creating virtual environment .venv ...
  %PYCMD% -m venv .venv || goto :fail
)
echo [2/3] Installing dependencies ...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :fail
echo [3/3] Fetching offline models (Kokoro TTS + Argos en->zh) ...
".venv\Scripts\python.exe" scripts\fetch_models.py || goto :fail
echo.
echo Setup complete. Double-click run_launcher.cmd to start.
pause
exit /b 0
:fail
echo.
echo Setup failed. See the messages above.
pause
exit /b 1
