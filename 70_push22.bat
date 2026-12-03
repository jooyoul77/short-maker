@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === push22 %DATE% %TIME% === > push22.log
%PY% tools\selftest_phase20.py >> push22.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_phase22.py >> push22.log 2>&1
if errorlevel 1 goto fail
git add studio/templates/product_short.json tools/ab_i2v.py tools/gen_action_images.py tools/selftest_phase20.py tools/selftest_phase22.py >> push22.log 2>&1
git commit -F msg22.txt >> push22.log 2>&1
set TRY=0
:push
git push origin main >> push22.log 2>&1
if not errorlevel 1 goto pushed
set /a TRY+=1
echo push failed try %TRY% >> push22.log
if %TRY% GEQ 3 goto pushfail
timeout /t 90 /nobreak >nul
git pull --rebase origin main >> push22.log 2>&1
goto push
:pushed
echo push rc=0 >> push22.log
goto log
:pushfail
echo push rc=FAIL >> push22.log
goto log
:fail
echo FAIL selftest >> push22.log
:log
git log --oneline -3 >> push22.log 2>&1
echo done
timeout /t 5 >nul
