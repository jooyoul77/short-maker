@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
set SLOT=%1
if "%SLOT%"=="" set SLOT=naver_1030
studio\.venv\Scripts\python.exe -m blog_auto.run --slot %SLOT% --dry-run
pause
