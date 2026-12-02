@echo off
setlocal
cd /d "%~dp0"
title short-maker studio (http://127.0.0.1:8100)
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set HF_HOME=D:\ai-cache\hf
set PY=studio\.venv\Scripts\python.exe
if not exist "%PY%" (
  echo [ERROR] %PY% not found. Run setup.bat first.
  pause
  exit /b 1
)
"%PY%" -c "import fastapi, uvicorn" >nul 2>&1
if errorlevel 1 (
  echo Installing fastapi / uvicorn ...
  "%PY%" -m pip install fastapi uvicorn
)
rem already running? then just open the browser
powershell -NoProfile -Command "try { (Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8100/api/config -TimeoutSec 2).StatusCode } catch { exit 1 }" >nul 2>&1
if not errorlevel 1 (
  echo studio is already running - opening browser.
  start "" http://127.0.0.1:8100
  exit /b 0
)
echo ============================================================
echo  short-maker studio  -  http://127.0.0.1:8100
echo  Close this window (or press Ctrl+C) to stop the server.
echo ============================================================
start "" /b powershell -NoProfile -Command "Start-Sleep -Seconds 3; Start-Process http://127.0.0.1:8100"
"%PY%" -m studio.app
echo.
echo Server stopped.
pause
