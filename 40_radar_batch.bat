@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
studio\.venv\Scripts\python.exe -m studio.radar_batch %* >> output\radar\batch_task.log 2>&1
