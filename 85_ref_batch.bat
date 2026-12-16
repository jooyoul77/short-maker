@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist output\ref mkdir output\ref
studio\.venv\Scripts\pythonw.exe -m studio.ref_batch --limit 3 >> output\ref\batch_task.log 2>&1
