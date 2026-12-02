@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === phase15 === > phase15.log
%PY% -m compileall -q studio tools >> phase15.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_cta.py >> phase15.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_polish.py >> phase15.log 2>&1
if errorlevel 1 goto fail
git add studio/pipeline/scenes.py studio/templates/product_short.json tools/selftest_cta.py 46_phase15.bat >> phase15.log 2>&1
git commit -F msg15.txt >> phase15.log 2>&1
git push origin main >> phase15.log 2>&1
echo push rc=%ERRORLEVEL% >> phase15.log
git log --oneline -3 >> phase15.log 2>&1
goto end
:fail
echo TEST FAILED - not committed >> phase15.log
:end
