@echo off
rem double-click = start the worker hidden (no terminal window). Log: output\worker\worker.log
cd /d "%~dp0"
start "" wscript.exe //B //Nologo "%~dp0shorts_worker_hidden.vbs"
