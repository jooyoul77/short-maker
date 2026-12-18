@echo off
rem GitHub 공용 채팅방 워커 시작 (창 없이 상주). 중지: chat\stop_chat_worker.bat
cd /d D:\shorts-maker
set PYTHONUTF8=1
start "gh-chat-worker" /min D:\shorts-maker\studio\.venv\Scripts\python.exe scripts\github_chat_worker.py
