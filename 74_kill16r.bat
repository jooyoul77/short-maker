@echo off
cd /d "%~dp0"
echo === kill 16r claude PID 19940 === > kill16.log
taskkill /f /t /pid 19940 >> kill16.log 2>&1
echo done
timeout /t 3 >nul
