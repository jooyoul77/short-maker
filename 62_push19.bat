@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === push19 === > push19.log
%PY% tools\selftest_phase19.py >> push19.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_phase18.py >> push19.log 2>&1
if errorlevel 1 goto fail
git add studio/pipeline/scenes.py tools/selftest_phase19.py tools/ab_i2v.py 61_phase19_ab.bat 62_push19.bat >> push19.log 2>&1
git commit -F msg19.txt >> push19.log 2>&1
git push origin main >> push19.log 2>&1
echo push rc=%ERRORLEVEL% >> push19.log
goto end
:fail
echo FAIL >> push19.log
:end
echo done
timeout /t 5 >nul
