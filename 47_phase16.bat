@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === phase16 === > phase16.log
%PY% -m compileall -q studio tools >> phase16.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_phase16.py >> phase16.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_cta.py >> phase16.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_polish.py >> phase16.log 2>&1
if errorlevel 1 goto fail
%PY% -m studio.worker --git-dry-run >> phase16.log 2>&1
git add studio/pipeline/scenes.py studio/worker.py config/radar_targets.json tools/selftest_phase16.py 47_phase16.bat >> phase16.log 2>&1
git add -f queue/orders/README.md >> phase16.log 2>&1
git commit -F msg16.txt >> phase16.log 2>&1
git push origin main >> phase16.log 2>&1
echo push rc=%ERRORLEVEL% >> phase16.log
git log --oneline -3 >> phase16.log 2>&1
goto end
:fail
echo TEST FAILED - not committed >> phase16.log
:end
