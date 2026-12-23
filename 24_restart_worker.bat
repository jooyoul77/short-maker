@echo off
rem restart the hidden worker. Fully detached (start ""), then report new PID + state after 5s. pause only on error.
setlocal
cd /d "%~dp0"
set ERR=0
call "%~dp027_stop_worker.bat"
ping -n 4 127.0.0.1 >nul
start "" /B wscript.exe //B //Nologo "%~dp0shorts_worker_hidden.vbs"
if errorlevel 1 set ERR=1
ping -n 6 127.0.0.1 >nul
set PIDF=%~dp0output\worker\worker.pid
if exist "%PIDF%" (
  set /p WPID=<"%PIDF%"
  echo worker PID: %WPID%
  tasklist /FI "PID eq %WPID%" /NH | find "%WPID%" >nul
  if errorlevel 1 ( echo state: NOT RUNNING & set ERR=1 ) else ( echo state: running )
) else (
  echo state: worker.pid not found & set ERR=1
)
echo restarted > restart_worker.log
if "%ERR%"=="1" pause
endlocal & exit /b %ERR%
