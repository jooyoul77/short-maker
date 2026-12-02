@echo off
setlocal
cd /d "%~dp0"
title all stills to I2V (kit mop)
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set PY=studio\.venv\Scripts\python.exe
echo ComfyUI must be running (5_start_comfyui.bat). GPU job: several minutes per scene.
echo Converting all still clips of kit mop to I2V video ...
"%PY%" -m studio.cli clip --kit mop --all-stills
echo.
echo Done. Open the studio (0_start_studio.bat) to review, then export.
pause
