@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === diag2 === > diag_worker_start.log
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'studio[.]worker|worker_loop|shorts_worker_hidden' -and $_.CommandLine -notmatch 'Get-CimInstance' } | Select-Object ProcessId,Name,CommandLine | Format-List" >> diag_worker_start.log 2>&1
echo --- worker --once (no bridge) --- >> diag_worker_start.log
%PY% -m studio.worker --once >> diag_worker_start.log 2>&1
echo rc=%ERRORLEVEL% >> diag_worker_start.log
