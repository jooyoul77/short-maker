@echo off
chcp 65001 >nul
title Cozy Block Lofi - Paper server (127.0.0.1:25565)
cd /d "%~dp0server"

if not exist server.jar (
  echo [setup] server.jar 가 없어 자동 준비합니다...
  set "PY=%~dp0..\studio\.venv\Scripts\python.exe"
  if not exist "%~dp0..\studio\.venv\Scripts\python.exe" set "PY=python"
  call "%%PY%%" setup_server.py || goto :fail
)

set "JAVA=java"
for /d %%D in ("%~dp0server\runtime\*") do if exist "%%D\bin\java.exe" set "JAVA=%%D\bin\java.exe"

echo [server] %JAVA%
"%JAVA%" -Xms2G -Xmx4G -XX:+UseG1GC -XX:+ParallelRefProcEnabled -XX:MaxGCPauseMillis=200 -jar server.jar --nogui
goto :eof

:fail
echo [error] 서버 준비 실패. README.md 의 문제 해결을 보세요.
pause
