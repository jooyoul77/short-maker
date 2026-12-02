@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set PY=studio\.venv\Scripts\python.exe
echo === rife selftest === > rife_test.log
"%PY%" -c "from studio import worker; worker.ensure_comfy(None)" >> rife_test.log 2>&1
"%PY%" -m studio.cli interp --kit mop --scene s02 --engine rife >> rife_test.log 2>&1
echo === done rc=%ERRORLEVEL% === >> rife_test.log
