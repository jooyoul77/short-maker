@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
echo === longform_radar --list ===
studio\.venv\Scripts\python.exe -m studio.longform_radar --list
echo === longform_radar --dry-run ===
studio\.venv\Scripts\python.exe -m studio.longform_radar --dry-run
echo rc=%ERRORLEVEL%
pause
