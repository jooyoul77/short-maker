@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
echo === push phase11 === > push11.log
git add studio tools presets .gitignore README.md >> push11.log 2>&1
git diff --cached --name-only >> push11.log 2>&1
git commit -q -F msg11.txt >> push11.log 2>&1
git log -1 --format=%%h >> push11.log
git push origin main >> push11.log 2>&1
echo === done rc=%ERRORLEVEL% === >> push11.log
