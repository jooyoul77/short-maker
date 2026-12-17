@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist output\longform mkdir output\longform
if not exist data\longform mkdir data\longform
studio\.venv\Scripts\pythonw.exe -m studio.longform_radar %* >> output\longform\radar_task.log 2>&1
