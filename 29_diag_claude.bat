@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
studio\.venv\Scripts\python.exe tools\diag_claude_auth.py interactive
