@echo off
rem wrapper for workers whose PATH lacks just: use PATH just, else the WinGet install
where just.exe >nul 2>nul
if not errorlevel 1 (just.exe %* & exit /b %errorlevel%)
"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Casey.Just_Microsoft.Winget.Source_8wekyb3d8bbwe\just.exe" %*
