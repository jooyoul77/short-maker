@echo off
setlocal
cd /d "%~dp0"
title shorts-queue watcher + Claude bridge
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set HF_HOME=D:\ai-cache\hf
set PY=studio\.venv\Scripts\python.exe
if not exist "%PY%" (
  echo [ERROR] %PY% not found. Run setup.bat first.
  pause
  exit /b 1
)
echo Watching Drive queue + claude_task_*.txt (bridge ON). Close this window to stop.
:loop
"%PY%" -m studio.worker --bridge %*
timeout /t 15 /nobreak >nul
goto loop
