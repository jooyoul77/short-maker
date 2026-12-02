@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === phase11 test === > phase11.log
%PY% tools\selftest_polish.py >> phase11.log 2>&1
echo selftest rc=%ERRORLEVEL% >> phase11.log
%PY% -m studio.remake --selftest >> phase11.log 2>&1
%PY% -m studio.radar_db --selftest >> phase11.log 2>&1
echo === done === >> phase11.log
