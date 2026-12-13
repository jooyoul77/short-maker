@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist "output\blog_auto\logs" mkdir "output\blog_auto\logs"
echo [%date% %time%] run --due >> "output\blog_auto\logs\scheduler.log"
studio\.venv\Scripts\python.exe -m blog_auto.run --due --publish >> "output\blog_auto\logs\scheduler.log" 2>&1
