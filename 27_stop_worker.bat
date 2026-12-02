@echo off
rem stops the worker (and its hidden loop) without removing the scheduled task
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0stop_worker.ps1"
echo stopped > stop_worker.log
