@echo off
rem livingpick_health 를 한 번 실행한다 (livingpick_health_hidden.vbs 가 창 없이 부른다).
rem 로그: output\livingpick_health_task.log
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist "output" mkdir "output"
set LOG=output\livingpick_health_task.log
set PY=studio\.venv\Scripts\python.exe
if not exist "%PY%" set PY=python
echo [%date% %time%] livingpick_health start --apply --browser (py=%PY%) >> "%LOG%"
"%PY%" scripts\livingpick_health.py --apply --browser >> "%LOG%" 2>&1
set RC=%ERRORLEVEL%
echo [%date% %time%] livingpick_health end rc=%RC% >> "%LOG%"
exit /b %RC%
