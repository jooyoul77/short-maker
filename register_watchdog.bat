@echo off
rem register the worker watchdog: every 10 minutes (alert only). add --auto-restart below if you want auto restart.
setlocal
cd /d "%~dp0"
set "PYW=%~dp0studio\.venv\Scripts\pythonw.exe"
set "SCRIPT=%~dp0scripts\worker_watchdog.py"
if not exist "%PYW%" (
  echo [!] not found: %PYW%
  exit /b 1
)
schtasks /Create /F /SC MINUTE /MO 10 /TN "ShortsWorkerWatchdog" /TR "\"%PYW%\" \"%SCRIPT%\"" || goto :err
echo Registered ShortsWorkerWatchdog (every 10 min). Log: output\worker\watchdog.log
exit /b 0
:err
echo [!] schtasks failed. Try running as Administrator.
exit /b 1
