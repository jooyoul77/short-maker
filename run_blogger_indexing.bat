@echo off
cd /d %~dp0
studio\.venv\Scripts\python.exe -m studio.tools.blogger_indexing diff
studio\.venv\Scripts\python.exe -m studio.tools.blogger_indexing submit --max 200
