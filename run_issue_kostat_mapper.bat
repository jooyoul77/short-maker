@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist output\issue_hub mkdir output\issue_hub
studio\.venv\Scripts\python.exe -m scripts.issue_kostat_mapper %* >> output\issue_hub\task.log 2>&1
