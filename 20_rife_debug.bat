@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
"%PY%" tools\comfy_rife.py --in output\mop\i2v\s02.raw.mp4 --out output\mop\i2v\rife_dbg.mp4 --multiplier 5 --model rife426.pth --src-fps 24 > rife_debug.log 2>&1
echo === rc=%ERRORLEVEL% === >> rife_debug.log
