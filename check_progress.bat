@echo off
rem Phase 64: 워커 진척률 확인 (더블클릭)
chcp 65001 >nul
cd /d "%~dp0"
set "PY=studio\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -m studio.progress %*
echo.
pause
