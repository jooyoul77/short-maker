@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
echo === push phase10 === > push10.log
git add studio tools presets .gitignore README.md >> push10.log 2>&1
git diff --cached --name-only >> push10.log 2>&1
git commit -q -F msg10.txt >> push10.log 2>&1
git log -1 --format=%%h >> push10.log
git push origin main >> push10.log 2>&1
echo === done rc=%ERRORLEVEL% === >> push10.log
