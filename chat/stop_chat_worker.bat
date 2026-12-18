@echo off
rem 채팅 워커 중지 (제목이 gh-chat-worker 인 프로세스를 포트 47454 로 찾아 종료)
for /f "tokens=5" %%p in ('netstat -ano ^| findstr "127.0.0.1:47454" ^| findstr LISTENING') do taskkill /PID %%p /F
