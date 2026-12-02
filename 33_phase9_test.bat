@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === phase9 live test === > phase9.log
%PY% -m compileall -q studio tools >> phase9.log 2>&1
%PY% tools\test_radar_live.py >> phase9.log 2>&1
%PY% -m studio.radar_db stats >> phase9.log 2>&1
netstat -ano | findstr ":810" >> phase9.log 2>&1
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":8100.*LISTENING"') do tasklist /fi "pid eq %%p" >> phase9.log 2>&1
echo === done === >> phase9.log
