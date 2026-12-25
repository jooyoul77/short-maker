@echo off
rem hidden worker loop WITH log file (logs\worker.log). Started by start_hidden.ps1 / worker_hidden_logged.vbs. Exit code 3 = another worker already running.
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set HF_HOME=D:\ai-cache\hf
set PY=studio\.venv\Scripts\python.exe
if not exist "%PY%" exit /b 1
if not exist logs mkdir logs
:loop
"%PY%" -m studio.worker --bridge >> logs\worker.log 2>&1
if errorlevel 3 exit /b 0
ping -n 16 127.0.0.1 >nul
goto loop
