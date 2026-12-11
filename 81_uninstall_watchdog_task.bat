@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_watchdog_task.ps1" -Uninstall
echo.
echo See the result above. Press any key to close.
pause >nul
