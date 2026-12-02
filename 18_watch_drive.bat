@echo off
setlocal
cd /d "%~dp0"
title shorts-queue watcher (Google Drive)
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set HF_HOME=D:\ai-cache\hf
set PY=studio\.venv\Scripts\python.exe
if not exist "%PY%" (
  echo [ERROR] %PY% not found. Run setup.bat first.
  pause
  exit /b 1
)
echo Watching Google Drive shorts-queue every 30s. Close this window to stop.
echo Log: output\worker\worker.log
:loop
"%PY%" -m studio.worker %*
echo worker exited (code %ERRORLEVEL%) - restarting in 15s ...
timeout /t 15 /nobreak >nul
goto loop
