@echo off
cd /d "%~dp0"
chcp 65001 >nul
echo === push26 %DATE% %TIME% === > push26.log
git add cozy_lofi >> push26.log 2>&1
git status --short >> push26.log 2>&1
git commit -F msg26.txt >> push26.log 2>&1
set TRY=0
:push
git push origin main >> push26.log 2>&1
if not errorlevel 1 goto pushed
set /a TRY+=1
echo push failed try %TRY% >> push26.log
if %TRY% GEQ 3 goto cleanup
timeout /t 60 /nobreak >nul
git pull --rebase origin main >> push26.log 2>&1
goto push
:pushed
echo push rc=0 >> push26.log
:cleanup
echo --- before kill --- >> push26.log
tasklist /fi "imagename eq java.exe" >> push26.log 2>&1
tasklist /fi "imagename eq node.exe" >> push26.log 2>&1
taskkill /f /im java.exe >> push26.log 2>&1
taskkill /f /im node.exe >> push26.log 2>&1
echo --- after kill --- >> push26.log
tasklist /fi "imagename eq java.exe" >> push26.log 2>&1
tasklist /fi "imagename eq node.exe" >> push26.log 2>&1
git log --oneline -3 >> push26.log 2>&1
echo done
timeout /t 5 >nul
