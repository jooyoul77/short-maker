@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === diag worker === > diag_worker_start.log
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'studio[.]worker|worker_loop|shorts_worker_hidden' } | Select-Object ProcessId,Name,CommandLine | Format-List" >> diag_worker_start.log 2>&1
echo --- import test --- >> diag_worker_start.log
%PY% -c "import studio.worker as w; print('import ok', w.LOG_DIR)" >> diag_worker_start.log 2>&1
echo --- worker --git-dry-run --- >> diag_worker_start.log
%PY% -m studio.worker --git-dry-run >> diag_worker_start.log 2>&1
echo --- schtasks --- >> diag_worker_start.log
schtasks /query /tn shorts-worker /v /fo list >> diag_worker_start.log 2>&1
