@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === phase16b === > phase16b.log
%PY% tools\selftest_phase16.py >> phase16b.log 2>&1
if errorlevel 1 goto fail
%PY% -m studio.worker --git-dry-run >> phase16b.log 2>&1
git add studio/worker.py 48_phase16b.bat >> phase16b.log 2>&1
git commit -F msg16b.txt >> phase16b.log 2>&1
git push origin main >> phase16b.log 2>&1
echo push rc=%ERRORLEVEL% >> phase16b.log
git log --oneline -2 >> phase16b.log 2>&1
goto end
:fail
echo TEST FAILED >> phase16b.log
:end
