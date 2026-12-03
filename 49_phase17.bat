@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === phase17 === > phase17.log
%PY% -m compileall -q studio tools >> phase17.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_phase17.py >> phase17.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_phase16.py >> phase17.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_cta.py >> phase17.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_polish.py >> phase17.log 2>&1
if errorlevel 1 goto fail
git add studio/guards.py studio/worker.py studio/pipeline/scenes.py studio/server/api.py studio/web/app.js presets/genre_product_fast.json presets/genre_product_hq.json presets/genre_story_scenic.json tools/selftest_phase17.py 49_phase17.bat >> phase17.log 2>&1
git commit -F msg17.txt >> phase17.log 2>&1
git push origin main >> phase17.log 2>&1
echo push rc=%ERRORLEVEL% >> phase17.log
git log --oneline -2 >> phase17.log 2>&1
goto end
:fail
echo TEST FAILED - not committed >> phase17.log
:end
