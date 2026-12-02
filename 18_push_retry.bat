@echo off
setlocal
cd /d "%~dp0"
git push origin main > push_phase3b.log 2>&1
type push_phase3b.log
pause
