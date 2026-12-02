@echo off
rem restart the hidden worker (new code) via the scheduled task
cd /d "%~dp0"
call "%~dp027_stop_worker.bat"
ping -n 4 127.0.0.1 >nul
start "" wscript.exe //B //Nologo "%~dp0shorts_worker_hidden.vbs"
echo restarted > restart_worker.log
