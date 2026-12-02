@echo off
setlocal
cd /d "%~dp0"
title batch run (no GPU steps)
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set HF_HOME=D:\ai-cache\hf
set PY=studio\.venv\Scripts\python.exe
echo GPU steps (image/clip) are NOT included. Add --with-gpu only if you really want them.
"%PY%" -m studio.batch %* > batch_run.log 2>&1
type batch_run.log
echo.
echo Log: batch_run.log   Report: output\reports\summary.csv
pause
