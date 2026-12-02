@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist output\radar mkdir output\radar
studio\.venv\Scripts\pythonw.exe -m studio.radar_batch %* >> output\radar\batch_task.log 2>&1
