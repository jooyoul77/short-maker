@echo off
cd /d "%~dp0"
studio\.venv\Scripts\python.exe -m studio.tools.coupang_fetch %*
