@echo off
rem hidden worker loop (started by shorts_worker_hidden.vbs). Exit code 3 = another worker already running.
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set HF_HOME=D:\ai-cache\hf
set WORKER_SIDE_MAX=3
set PY=studio\.venv\Scripts\python.exe
if not exist "%PY%" exit /b 1
:loop
"%PY%" -m studio.worker --bridge
if errorlevel 3 exit /b 0
ping -n 16 127.0.0.1 >nul
goto loop
