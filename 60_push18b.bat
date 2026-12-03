@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === push18b === > push18b.log
%PY% -m compileall -q studio tools >> push18b.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_phase18.py >> push18b.log 2>&1
if errorlevel 1 goto fail
git add studio/worker.py tools/selftest_phase18.py 59_admin_restart_worker2.bat 60_push18b.bat >> push18b.log 2>&1
git commit -F msg18b.txt >> push18b.log 2>&1
git push origin main >> push18b.log 2>&1
echo push rc=%ERRORLEVEL% >> push18b.log
git log --oneline -2 >> push18b.log 2>&1
goto end
:fail
echo TEST FAILED >> push18b.log
:end
