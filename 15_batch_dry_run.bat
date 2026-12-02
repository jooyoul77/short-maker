@echo off
setlocal
cd /d "%~dp0"
title batch dry-run
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set HF_HOME=D:\ai-cache\hf
set PY=studio\.venv\Scripts\python.exe
"%PY%" -m studio.batch --dry-run %*
echo.
echo (dry-run: nothing was executed. Edit kits\list.txt, then run 16_batch_run.bat)
pause
