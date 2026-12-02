@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
echo === push phase9 === > push9.log
git add studio tools presets .gitignore README.md >> push9.log 2>&1
git diff --cached --name-only >> push9.log 2>&1
git commit -q -F msg9.txt >> push9.log 2>&1
git log -1 --format=%%h >> push9.log
git push origin main >> push9.log 2>&1
echo === done rc=%ERRORLEVEL% === >> push9.log
