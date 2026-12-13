@echo off
rem Survival signal collector. Reads only; writes only data\system.db and logs\.
rem Usage: run_collector.bat          (one run)
rem        run_collector.bat 60       (repeat every 60 seconds)
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo [setup] creating .venv inside control_tower_mvp only
  python -m venv .venv || exit /b 1
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || exit /b 1
)
if "%1"=="" (
  ".venv\Scripts\python.exe" collector.py --once
) else (
  ".venv\Scripts\python.exe" collector.py --loop %1
)
