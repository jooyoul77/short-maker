@echo off
rem restart worker window so new code + --bridge take effect (kills old watcher windows, starts 18_watch_drive.bat)
cd /d "%~dp0"
taskkill /F /T /FI "WINDOWTITLE eq shorts-queue watcher*" >nul 2>&1
timeout /t 3 /nobreak >nul
start "shorts-queue watcher" /min cmd /c "%~dp018_watch_drive.bat"
echo restarted > restart_worker.log
