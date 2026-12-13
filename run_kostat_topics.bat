@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist output\kostat mkdir output\kostat
studio\.venv\Scripts\pythonw.exe -m scripts.kostat_topics %* >> output\kostat\task.log 2>&1
if errorlevel 1 goto :eof
if "%~1"=="" call run_issue_kostat_mapper.bat
