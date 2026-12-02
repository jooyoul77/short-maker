@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
studio\.venv\Scripts\python.exe tools\radar_smoke.py > phase13_smoke.log 2>&1
echo smoke rc=%ERRORLEVEL% >> phase13_smoke.log
