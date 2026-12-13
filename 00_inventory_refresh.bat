@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
studio\.venv\Scripts\python.exe -m blog_auto.inventory --init --refresh
pause
