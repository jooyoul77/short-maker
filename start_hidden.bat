@echo off
rem 워커 숨김 기동 (창 없음 + logs\*.log). 인자: worker | chat | all(기본)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_hidden.ps1" %*
