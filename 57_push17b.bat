@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === push17b === > push17b.log
%PY% -m compileall -q studio >> push17b.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_phase17.py >> push17b.log 2>&1
if errorlevel 1 goto fail
git add studio/worker.py stop_worker.ps1 57_push17b.bat >> push17b.log 2>&1
git commit -F msg17b.txt >> push17b.log 2>&1
git push origin main >> push17b.log 2>&1
echo push rc=%ERRORLEVEL% >> push17b.log
git log --oneline -2 >> push17b.log 2>&1
goto end
:fail
echo TEST FAILED >> push17b.log
:end
