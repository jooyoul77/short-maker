@echo off
cd /d %~dp0
studio\.venv\Scripts\python.exe -m studio.tools.paper_topic_miner --build
if errorlevel 1 pause
