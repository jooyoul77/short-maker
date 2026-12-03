@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === push21 %DATE% %TIME% === > push21.log
%PY% tools\selftest_phase20.py >> push21.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_phase19.py >> push21.log 2>&1
if errorlevel 1 goto fail
%PY% tools\ab_i2v.py --report-only output\_ab\compress_20261203_1117 --override tools\override_compress_20261203_1117.json >> push21.log 2>&1
echo report rc=%ERRORLEVEL% >> push21.log
git add tools/ab_i2v.py tools/comfy_i2v.py tools/selftest_phase20.py >> push21.log 2>&1
git commit -F msg21.txt >> push21.log 2>&1
set TRY=0
:push
git push origin main >> push21.log 2>&1
if not errorlevel 1 goto pushed
set /a TRY+=1
echo push failed try %TRY% >> push21.log
if %TRY% GEQ 3 goto pushfail
timeout /t 90 /nobreak >nul
git pull --rebase origin main >> push21.log 2>&1
goto push
:pushed
echo push rc=0 >> push21.log
goto log
:pushfail
echo push rc=FAIL >> push21.log
goto log
:fail
echo FAIL selftest >> push21.log
:log
git log --oneline -3 >> push21.log 2>&1
echo done
timeout /t 5 >nul
