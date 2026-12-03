@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === phase19 === > phase19.log
%PY% tools\selftest_phase19.py >> phase19.log 2>&1
if errorlevel 1 goto fail
%PY% tools\ab_i2v.py >> phase19.log 2>&1
echo ab rc=%ERRORLEVEL% >> phase19.log
goto end
:fail
echo FAIL >> phase19.log
:end
echo done
timeout /t 5 >nul
