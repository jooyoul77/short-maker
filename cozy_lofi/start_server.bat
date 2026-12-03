@echo off
title Cozy Block Lofi - Paper server (127.0.0.1:25565)
cd /d "%~dp0server"

if not exist server.jar (
  echo [setup] server.jar not found - preparing it automatically...
  call "%~dp0..\studio\.venv\Scripts\python.exe" setup_server.py
  if errorlevel 1 goto fail
)

set "JAVA=java"
for /d %%D in ("%~dp0server\runtime\*") do if exist "%%D\bin\java.exe" set "JAVA=%%D\bin\java.exe"

echo [server] %JAVA%
"%JAVA%" -Xms2G -Xmx4G -XX:+UseG1GC -XX:+ParallelRefProcEnabled -XX:MaxGCPauseMillis=200 -jar server.jar --nogui
goto end

:fail
echo [error] server setup failed. See README.md (troubleshooting).
pause

:end
