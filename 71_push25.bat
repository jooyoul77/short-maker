@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === push25 %DATE% %TIME% === > push25.log
%PY% tools\selftest_phase25.py >> push25.log 2>&1
if errorlevel 1 goto fail
git add studio/worker.py tools/selftest_phase25.py >> push25.log 2>&1
git commit -F msg25.txt >> push25.log 2>&1
set TRY=0
:push
git push origin main >> push25.log 2>&1
if not errorlevel 1 goto pushed
set /a TRY+=1
echo push failed try %TRY% >> push25.log
if %TRY% GEQ 3 goto pushfail
timeout /t 90 /nobreak >nul
git pull --rebase origin main >> push25.log 2>&1
goto push
:pushed
echo push rc=0 >> push25.log
goto log
:pushfail
echo push rc=FAIL >> push25.log
goto log
:fail
echo FAIL selftest >> push25.log
:log
git log --oneline -3 >> push25.log 2>&1
echo done
timeout /t 5 >nul
