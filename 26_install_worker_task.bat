@echo off
rem installs the "shorts-queue-worker" scheduled task (starts hidden at logon), stops old windowed workers, starts it once
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0install_worker_task.ps1"
